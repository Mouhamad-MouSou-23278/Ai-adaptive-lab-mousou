"""
Workspace routes: create isolated student workspace and manage workspace files.
Strict filename validation, path traversal prevention, file count & size limits.
"""

import os
import re
from pathlib import Path
from typing import Annotated, List
from uuid import UUID

import aiofiles
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.lab import Lab
from app.models.user import User, UserRole
from app.models.workspace import Workspace
from app.modules.templates.registry import registry

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

WORKSPACES_ROOT = Path(os.environ.get("WORKSPACES_ROOT", "./workspaces")).resolve()
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")
_DEFAULT_MAX_FILES = 50
_DEFAULT_MAX_FILE_BYTES = 1048576  # 1 MB

_STARTER_CODE = {
    "java": (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(\"Hello, World!\");\n"
        "    }\n"
        "}\n"
    ),
    "python": "print('Hello, World!')\n",
    "cpp": (
        "#include <iostream>\n"
        "int main() {\n"
        "    std::cout << \"Hello, World!\" << std::endl;\n"
        "    return 0;\n"
        "}\n"
    ),
    "javascript": "console.log('Hello, World!');\n",
}


class CreateWorkspaceRequest(BaseModel):
    lab_id: UUID


class WorkspaceOut(BaseModel):
    id: str
    student_id: str
    lab_id: str
    template_id: str
    language: str
    start_file: str
    stdin_required: bool
    total_size_bytes: int


class FileInfo(BaseModel):
    name: str
    size_bytes: int
    content: str


class FileWriteRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    content: str = Field(default="")


class FileUpdateRequest(BaseModel):
    content: str = Field(default="")


def validate_safe_filename(filename: str) -> str:
    """Strictly validate filename against path traversal and unsafe characters."""
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename: path traversal or directory separators are not allowed.",
        )
    if not _SAFE_FILENAME_RE.match(filename) or filename.startswith("."):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename: only alphanumeric, dot, underscore, and hyphen characters are allowed.",
        )
    return filename


def _resolve_workspace_file(workspace_dir: Path, filename: str) -> Path:
    validate_safe_filename(filename)
    target = (workspace_dir / filename).resolve()
    if target.parent != workspace_dir.resolve():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path escape attempt rejected.",
        )
    return target


async def _get_owned_workspace(
    workspace_id: UUID, user: User, db: AsyncSession
) -> Workspace:
    result = await db.execute(
        select(Workspace)
        .options(selectinload(Workspace.lab))
        .where(Workspace.id == workspace_id)
    )
    ws = result.scalar_one_or_none()
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
    if str(ws.student_id) != str(user.id) and user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not workspace owner.")
    return ws


def _to_workspace_out(ws: Workspace) -> WorkspaceOut:
    return WorkspaceOut(
        id=str(ws.id),
        student_id=str(ws.student_id),
        lab_id=str(ws.lab_id),
        template_id=ws.lab.template_id,
        language=ws.lab.language,
        start_file=ws.lab.start_file,
        stdin_required=ws.lab.stdin_required,
        total_size_bytes=ws.total_size_bytes or 0,
    )


@router.get("", response_model=List[WorkspaceOut])
async def list_my_workspaces(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> List[WorkspaceOut]:
    result = await db.execute(
        select(Workspace)
        .options(selectinload(Workspace.lab))
        .where(Workspace.student_id == current_user.id)
        .order_by(Workspace.created_at.desc())
    )
    return [_to_workspace_out(ws) for ws in result.scalars().all()]


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: CreateWorkspaceRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceOut:
    lab_res = await db.execute(select(Lab).where(Lab.id == payload.lab_id))
    lab = lab_res.scalar_one_or_none()
    if lab is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lab not found.")

    # Return existing workspace if student already has one for this lab
    existing_res = await db.execute(
        select(Workspace)
        .options(selectinload(Workspace.lab))
        .where(Workspace.student_id == current_user.id, Workspace.lab_id == lab.id)
    )
    existing = existing_res.scalar_one_or_none()
    if existing:
        return _to_workspace_out(existing)

    ws = Workspace(
        student_id=current_user.id,
        lab_id=lab.id,
        files_path="",
        total_size_bytes=0,
    )
    db.add(ws)
    await db.flush()

    ws_dir = (WORKSPACES_ROOT / str(ws.id)).resolve()
    ws_dir.mkdir(parents=True, exist_ok=True)
    ws.files_path = str(ws_dir)

    # Create starter file
    start_file = validate_safe_filename(lab.start_file)
    starter_content = _STARTER_CODE.get(lab.language, "")
    starter_path = _resolve_workspace_file(ws_dir, start_file)
    async with aiofiles.open(starter_path, "w", encoding="utf-8") as f:
        await f.write(starter_content)

    ws.total_size_bytes = len(starter_content.encode("utf-8"))
    await db.commit()
    await db.refresh(ws)

    # Re-load with lab relationship
    return await get_workspace(ws.id, current_user, db)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
async def get_workspace(
    workspace_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceOut:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    return _to_workspace_out(ws)


@router.get("/{workspace_id}/files", response_model=List[FileInfo])
async def list_files(
    workspace_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> List[FileInfo]:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    ws_dir = Path(ws.files_path)
    if not ws_dir.exists():
        ws_dir.mkdir(parents=True, exist_ok=True)

    files: List[FileInfo] = []
    for entry in sorted(ws_dir.iterdir()):
        if entry.is_file():
            async with aiofiles.open(entry, "r", encoding="utf-8", errors="replace") as f:
                content = await f.read()
            files.append(
                FileInfo(
                    name=entry.name,
                    size_bytes=entry.stat().st_size,
                    content=content,
                )
            )
    return files


@router.post("/{workspace_id}/files", response_model=FileInfo, status_code=status.HTTP_201_CREATED)
async def create_file(
    workspace_id: UUID,
    payload: FileWriteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> FileInfo:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    ws_dir = Path(ws.files_path)
    ws_dir.mkdir(parents=True, exist_ok=True)

    template = registry.get_template(ws.lab.template_id)
    max_files = template.file_rules.max_files if template else _DEFAULT_MAX_FILES
    max_size = template.file_rules.max_file_size_bytes if template else _DEFAULT_MAX_FILE_BYTES

    existing_files = [p for p in ws_dir.iterdir() if p.is_file()]
    if len(existing_files) >= max_files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File count limit ({max_files}) exceeded.",
        )

    content_bytes = len(payload.content.encode("utf-8"))
    if content_bytes > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size exceeds limit ({max_size} bytes).",
        )

    target = _resolve_workspace_file(ws_dir, payload.name)
    if target.exists():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="File already exists.")

    async with aiofiles.open(target, "w", encoding="utf-8") as f:
        await f.write(payload.content)

    ws.total_size_bytes = sum(p.stat().st_size for p in ws_dir.iterdir() if p.is_file())
    await db.commit()
    return FileInfo(name=target.name, size_bytes=content_bytes, content=payload.content)


@router.put("/{workspace_id}/files/{filename}", response_model=FileInfo)
async def update_file(
    workspace_id: UUID,
    filename: str,
    payload: FileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> FileInfo:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    ws_dir = Path(ws.files_path)
    target = _resolve_workspace_file(ws_dir, filename)

    template = registry.get_template(ws.lab.template_id)
    max_size = template.file_rules.max_file_size_bytes if template else _DEFAULT_MAX_FILE_BYTES
    content_bytes = len(payload.content.encode("utf-8"))
    if content_bytes > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size exceeds limit ({max_size} bytes).",
        )

    async with aiofiles.open(target, "w", encoding="utf-8") as f:
        await f.write(payload.content)

    ws.total_size_bytes = sum(p.stat().st_size for p in ws_dir.iterdir() if p.is_file())
    await db.commit()
    return FileInfo(name=target.name, size_bytes=content_bytes, content=payload.content)


@router.delete("/{workspace_id}/files/{filename}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    workspace_id: UUID,
    filename: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    ws_dir = Path(ws.files_path)
    target = _resolve_workspace_file(ws_dir, filename)
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    target.unlink()
    ws.total_size_bytes = sum(p.stat().st_size for p in ws_dir.iterdir() if p.is_file())
    await db.commit()
