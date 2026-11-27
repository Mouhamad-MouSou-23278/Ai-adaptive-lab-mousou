"""
Workspace routes: create isolated student workspace, manage workspace files
(create, read, update, rename, delete) with strict security rules, and
optional grounded compiler diagnostic explanation.
"""

import os
import re
from pathlib import Path
from typing import Annotated, Any, Dict, List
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
from app.modules.environment_config.llm_extractor import llm_extractor
from app.modules.templates.registry import registry

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

WORKSPACES_ROOT = Path(os.environ.get("WORKSPACES_ROOT", "./workspaces")).resolve()
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")
_DEFAULT_MAX_FILES = 50
_DEFAULT_MAX_FILE_BYTES = 1048576  # 1 MB


def _starter_code_for_lab(language: str, start_file: str, stdin_required: bool) -> str:
    if language == "java":
        cls = Path(start_file).stem or "Main"
        if stdin_required:
            return (
                "import java.util.Scanner;\n\n"
                f"public class {cls} {{\n"
                "    public static void main(String[] args) {\n"
                "        Scanner scanner = new Scanner(System.in);\n"
                "        System.out.print(\"Enter your name: \");\n"
                "        System.out.flush();\n"
                "        if (scanner.hasNextLine()) {\n"
                "            String name = scanner.nextLine();\n"
                "            System.out.println(\"Hello, \" + name + \"!\");\n"
                "        }\n"
                "        scanner.close();\n"
                "    }\n"
                "}\n"
            )
        return (
            f"public class {cls} {{\n"
            "    public static void main(String[] args) {\n"
            "        System.out.println(\"Hello from Java Lab!\");\n"
            "    }\n"
            "}\n"
        )
    if language == "python":
        if stdin_required:
            return "name = input('Enter your name: ')\nprint(f'Hello, {name}!')\n"
        return "print('Hello from Python Lab!')\n"
    if language == "cpp":
        if stdin_required:
            return (
                "#include <iostream>\n#include <string>\n\n"
                "int main() {\n"
                "    std::string name;\n"
                "    std::cout << \"Enter your name: \" << std::flush;\n"
                "    std::getline(std::cin, name);\n"
                "    std::cout << \"Hello, \" << name << \"!\" << std::endl;\n"
                "    return 0;\n"
                "}\n"
            )
        return (
            "#include <iostream>\n\n"
            "int main() {\n"
            "    std::cout << \"Hello from C++ Lab!\" << std::endl;\n"
            "    return 0;\n"
            "}\n"
        )
    return "console.log('Hello from Node.js Lab!');\n"


class CreateWorkspaceRequest(BaseModel):
    lab_id: UUID


class WorkspaceOut(BaseModel):
    id: str
    student_id: str
    lab_id: str
    course_name: str
    course_code: str
    template_id: str
    language: str
    runtime_version: str
    start_file: str
    stdin_required: bool
    persistent_workspace: bool
    max_files: int
    max_file_size_bytes: int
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


class FileRenameRequest(BaseModel):
    new_name: str = Field(..., min_length=1, max_length=120)


class ExplainErrorRequest(BaseModel):
    filename: str
    diagnostics: List[Dict[str, Any]]


def validate_safe_filename(filename: str) -> str:
    """Strictly validate filename against path traversal and unsafe characters."""
    if not filename or "\x00" in filename or ".." in filename or "/" in filename or "\\" in filename:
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


def _validate_extension_for_workspace(ws: Workspace, filename: str) -> None:
    template = registry.get_template(ws.lab.template_id)
    if template and template.file_rules.allowed_extensions:
        ext = Path(filename).suffix.lower()
        if ext not in template.file_rules.allowed_extensions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Extension '{ext or '(none)'}' is not allowed for template "
                    f"'{ws.lab.template_id}'. Allowed: {template.file_rules.allowed_extensions}"
                ),
            )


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
    template = registry.get_template(ws.lab.template_id)
    return WorkspaceOut(
        id=str(ws.id),
        student_id=str(ws.student_id),
        lab_id=str(ws.lab_id),
        course_name=ws.lab.course_name,
        course_code=ws.lab.course_code,
        template_id=ws.lab.template_id,
        language=ws.lab.language,
        runtime_version=ws.lab.runtime_version,
        start_file=ws.lab.start_file,
        stdin_required=ws.lab.stdin_required,
        persistent_workspace=ws.lab.persistent_workspace,
        max_files=template.file_rules.max_files if template else _DEFAULT_MAX_FILES,
        max_file_size_bytes=(
            template.file_rules.max_file_size_bytes if template else _DEFAULT_MAX_FILE_BYTES
        ),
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

    start_file = validate_safe_filename(lab.start_file)
    starter_content = _starter_code_for_lab(lab.language, start_file, lab.stdin_required)
    starter_path = _resolve_workspace_file(ws_dir, start_file)
    async with aiofiles.open(starter_path, "w", encoding="utf-8") as f:
        await f.write(starter_content)

    ws.total_size_bytes = len(starter_content.encode("utf-8"))
    await db.commit()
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
    _validate_extension_for_workspace(ws, payload.name)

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
    _validate_extension_for_workspace(ws, filename)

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


@router.patch("/{workspace_id}/files/{filename}", response_model=FileInfo)
async def rename_file(
    workspace_id: UUID,
    filename: str,
    payload: FileRenameRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> FileInfo:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    _validate_extension_for_workspace(ws, payload.new_name)

    ws_dir = Path(ws.files_path)
    src = _resolve_workspace_file(ws_dir, filename)
    dst = _resolve_workspace_file(ws_dir, payload.new_name)

    if not src.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source file not found.")
    if dst.exists():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Destination file already exists.")

    src.rename(dst)
    async with aiofiles.open(dst, "r", encoding="utf-8", errors="replace") as f:
        content = await f.read()

    return FileInfo(name=dst.name, size_bytes=dst.stat().st_size, content=content)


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


@router.post("/{workspace_id}/explain-error")
async def explain_compiler_error(
    workspace_id: UUID,
    payload: ExplainErrorRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, str]:
    """Optional, non-authoritative AI explanation grounded strictly in compiler diagnostics."""
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    ws_dir = Path(ws.files_path)
    target = _resolve_workspace_file(ws_dir, payload.filename)
    source_code = ""
    if target.exists():
        async with aiofiles.open(target, "r", encoding="utf-8", errors="replace") as f:
            source_code = await f.read()

    explanation = await llm_extractor.explain_compiler_error(
        language=ws.lab.language,
        filename=payload.filename,
        source_code=source_code,
        diagnostics=payload.diagnostics,
    )
    return {"explanation": explanation}
