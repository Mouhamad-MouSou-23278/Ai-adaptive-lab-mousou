"""
Workspace routes: create isolated student workspace + isolated sandbox PostgreSQL DB,
manage workspace files (create, read, update, rename, delete) with strict security rules,
inspect/reset isolated DB, and Student AI IDE endpoints (explain, optimize, chat, auto-fix).
"""

import os
import re
from pathlib import Path
from typing import Annotated, Any, Dict, List, Optional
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
from app.modules.ai_assistant.service import workspace_ai
from app.modules.environment_config.llm_extractor import llm_extractor
from app.modules.execution.sql_runner import sandbox_db_manager
from app.modules.templates.registry import registry

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

WORKSPACES_ROOT = Path(os.environ.get("WORKSPACES_ROOT", "./workspaces")).resolve()
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")
_DEFAULT_MAX_FILES = 50
_DEFAULT_MAX_FILE_BYTES = 1048576  # 1 MB


def _starter_files_for_lab(
    language: str, start_file: str, stdin_required: bool, database_enabled: bool, init_sql: Optional[str]
) -> Dict[str, str]:
    files: Dict[str, str] = {}
    if database_enabled and language == "java":
        cls = Path(start_file).stem or "Main"
        files[start_file] = (
            "import java.sql.*;\n\n"
            f"public class {cls} {{\n"
            "    public static void main(String[] args) {\n"
            '        String url = System.getenv("JDBC_URL");\n'
            '        String user = System.getenv("DB_USER");\n'
            '        String pass = System.getenv("DB_PASSWORD");\n\n'
            "        try (Connection conn = DriverManager.getConnection(url, user, pass)) {\n"
            '            System.out.println("Connected to isolated PostgreSQL sandbox: " + System.getenv("DB_NAME"));\n'
            "            try (Statement st = conn.createStatement()) {\n"
            '                st.execute("CREATE TABLE IF NOT EXISTS students (id SERIAL PRIMARY KEY, name VARCHAR(100), grade INT)");\n'
            '                try (PreparedStatement ps = conn.prepareStatement("INSERT INTO students (name, grade) VALUES (?, ?)")) {\n'
            "                    ps.setString(1, \"Amina\");\n"
            "                    ps.setInt(2, 95);\n"
            "                    ps.executeUpdate();\n"
            "                }\n"
            '                try (ResultSet rs = st.executeQuery("SELECT id, name, grade FROM students ORDER BY id")) {\n'
            "                    while (rs.next()) {\n"
            '                        System.out.printf("Row -> id=%d, name=%s, grade=%d%n", rs.getInt(1), rs.getString(2), rs.getInt(3));\n'
            "                    }\n"
            "                }\n"
            "            }\n"
            "        } catch (SQLException e) {\n"
            '            System.err.println("Database error: " + e.getMessage());\n'
            "        }\n"
            "    }\n"
            "}\n"
        )
        files["queries.sql"] = init_sql.strip() + "\n" if init_sql and init_sql.strip() else (
            "-- Run pure SQL statements directly in your isolated PostgreSQL sandbox!\n"
            "SELECT * FROM students;\n"
        )
        return files

    if language == "sql":
        files[start_file] = init_sql.strip() + "\n" if init_sql and init_sql.strip() else (
            "-- Isolated PostgreSQL Sandbox\n"
            "CREATE TABLE IF NOT EXISTS courses (\n"
            "    id SERIAL PRIMARY KEY,\n"
            "    code VARCHAR(20) NOT NULL,\n"
            "    title VARCHAR(100) NOT NULL\n"
            ");\n\n"
            "INSERT INTO courses (code, title) VALUES ('CS201', 'Database Systems');\n"
            "SELECT * FROM courses;\n"
        )
        return files

    if language == "java":
        cls = Path(start_file).stem or "Main"
        if stdin_required:
            files[start_file] = (
                "import java.util.Scanner;\n\n"
                f"public class {cls} {{\n"
                "    public static void main(String[] args) {\n"
                "        Scanner scanner = new Scanner(System.in);\n"
                '        System.out.print("Enter your name: ");\n'
                "        System.out.flush();\n"
                "        if (scanner.hasNextLine()) {\n"
                "            String name = scanner.nextLine();\n"
                '            System.out.println("Hello, " + name + "!");\n'
                "        }\n"
                "        scanner.close();\n"
                "    }\n"
                "}\n"
            )
        else:
            files[start_file] = (
                f"public class {cls} {{\n"
                "    public static void main(String[] args) {\n"
                '        System.out.println("Hello from Java Lab!");\n'
                "    }\n"
                "}\n"
            )
        return files

    if language == "python":
        if database_enabled:
            files[start_file] = (
                "import os\n"
                'print("Sandbox DB ready:", os.environ.get("DB_NAME"))\n'
            )
            files["queries.sql"] = init_sql.strip() + "\n" if init_sql and init_sql.strip() else "SELECT NOW();\n"
        elif stdin_required:
            files[start_file] = "name = input('Enter your name: ')\nprint(f'Hello, {name}!')\n"
        else:
            files[start_file] = "print('Hello from Python Lab!')\n"
        return files

    if language == "cpp":
        if stdin_required:
            files[start_file] = (
                "#include <iostream>\n#include <string>\n\n"
                "int main() {\n"
                "    std::string name;\n"
                '    std::cout << "Enter your name: " << std::flush;\n'
                "    std::getline(std::cin, name);\n"
                '    std::cout << "Hello, " << name << "!" << std::endl;\n'
                "    return 0;\n"
                "}\n"
            )
        else:
            files[start_file] = (
                "#include <iostream>\n\n"
                "int main() {\n"
                '    std::cout << "Hello from C++ Lab!" << std::endl;\n'
                "    return 0;\n"
                "}\n"
            )
        return files

    files[start_file] = "console.log('Hello from Node.js Lab!');\n"
    return files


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
    database_enabled: bool = False
    database_engine: Optional[str] = None
    db_name: Optional[str] = None
    db_user: Optional[str] = None
    allowed_extensions: List[str] = Field(default_factory=list)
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


class AIExplainSelectionRequest(BaseModel):
    filename: str
    selection: str = Field(default="")
    question: Optional[str] = None
    language_mode: str = "en"


class AIOptimizeRequest(BaseModel):
    filename: str
    selection: str = Field(default="")
    focus: List[str] = Field(default_factory=lambda: ["security", "efficiency", "clean_code"])


class AIAutoFixRequest(BaseModel):
    active_file: str
    diagnostics: List[Dict[str, Any]] = Field(default_factory=list)
    terminal_stdout: str = ""
    terminal_stderr: str = ""
    sql_error: Optional[str] = None


class AIChatMessage(BaseModel):
    role: str
    content: str


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    selected_files: List[str] = Field(default_factory=list)
    active_file: Optional[str] = None
    selection: Optional[str] = None
    include_terminal: bool = True
    terminal_stdout: str = ""
    terminal_stderr: str = ""
    diagnostics: List[Dict[str, Any]] = Field(default_factory=list)
    sql_error: Optional[str] = None
    history: List[AIChatMessage] = Field(default_factory=list)
    language_mode: str = "en"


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


async def ensure_workspace_sandbox_db(ws: Workspace, db: AsyncSession) -> None:
    """Idempotently provision an isolated PostgreSQL DB & role if the lab uses a database."""
    template = registry.get_template(ws.lab.template_id)
    db_enabled = bool(ws.lab.database_enabled or (template and template.database_engine))
    if not db_enabled:
        return
    if ws.db_name and ws.db_user and ws.db_password:
        return
    db_name, db_user, db_password, initialized = await sandbox_db_manager.ensure_workspace_db(
        workspace_id=str(ws.id),
        existing_db_name=ws.db_name,
        existing_db_user=ws.db_user,
        existing_db_password=ws.db_password,
        init_sql=ws.lab.init_sql,
    )
    ws.db_name = db_name
    ws.db_user = db_user
    ws.db_password = db_password
    ws.db_initialized = initialized
    await db.commit()
    await db.refresh(ws)


async def _read_workspace_files_map(ws: Workspace) -> Dict[str, str]:
    ws_dir = Path(ws.files_path)
    out: Dict[str, str] = {}
    if not ws_dir.exists():
        return out
    for entry in sorted(ws_dir.iterdir()):
        if entry.is_file() and not entry.is_symlink():
            async with aiofiles.open(entry, "r", encoding="utf-8", errors="replace") as f:
                out[entry.name] = await f.read()
    return out


def _to_workspace_out(ws: Workspace) -> WorkspaceOut:
    template = registry.get_template(ws.lab.template_id)
    db_enabled = bool(ws.lab.database_enabled or (template and template.database_engine))
    db_engine = ws.lab.database_engine or (template.database_engine if template else None)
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
        database_enabled=db_enabled,
        database_engine=db_engine,
        db_name=ws.db_name,
        db_user=ws.db_user,
        allowed_extensions=template.file_rules.allowed_extensions if template else [],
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
        await ensure_workspace_sandbox_db(existing, db)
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

    template = registry.get_template(lab.template_id)
    db_enabled = bool(lab.database_enabled or (template and template.database_engine))
    start_file = validate_safe_filename(lab.start_file)
    starter_map = _starter_files_for_lab(
        lab.language, start_file, lab.stdin_required, db_enabled, lab.init_sql
    )
    total_bytes = 0
    for fname, content in starter_map.items():
        fpath = _resolve_workspace_file(ws_dir, fname)
        async with aiofiles.open(fpath, "w", encoding="utf-8") as f:
            await f.write(content)
        total_bytes += len(content.encode("utf-8"))

    ws.total_size_bytes = total_bytes

    if db_enabled:
        db_name, db_user, db_password, initialized = await sandbox_db_manager.ensure_workspace_db(
            workspace_id=str(ws.id),
            init_sql=lab.init_sql,
        )
        ws.db_name = db_name
        ws.db_user = db_user
        ws.db_password = db_password
        ws.db_initialized = initialized

    await db.commit()
    return await get_workspace(ws.id, current_user, db)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
async def get_workspace(
    workspace_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> WorkspaceOut:
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    await ensure_workspace_sandbox_db(ws, db)
    return _to_workspace_out(ws)


@router.get("/{workspace_id}/db/state")
async def get_workspace_db_state(
    workspace_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Return isolated PostgreSQL schema, row counts, and table row previews."""
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    await ensure_workspace_sandbox_db(ws, db)
    if not ws.db_name or not ws.db_user or not ws.db_password:
        return {"enabled": False, "tables": []}
    state = await sandbox_db_manager.inspect_database_state(
        ws.db_name, ws.db_user, ws.db_password
    )
    return {"enabled": True, **state}


@router.post("/{workspace_id}/db/reset")
async def reset_workspace_db(
    workspace_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Reset the student's isolated PostgreSQL database schema and re-apply starter SQL."""
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    await ensure_workspace_sandbox_db(ws, db)
    if not ws.db_name or not ws.db_user or not ws.db_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database sandbox is not enabled for this lab.",
        )
    return await sandbox_db_manager.reset_workspace_db(
        ws.db_name, ws.db_user, ws.db_password, init_sql=ws.lab.init_sql
    )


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


@router.post("/{workspace_id}/ai/explain")
async def ai_explain_selection(
    workspace_id: UUID,
    payload: AIExplainSelectionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Explain selected code lines in plain academic terms."""
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    files_map = await _read_workspace_files_map(ws)
    target = _resolve_workspace_file(Path(ws.files_path), payload.filename)
    full_code = files_map.get(target.name, "")
    return await workspace_ai.explain_selection(
        language=ws.lab.language,
        filename=target.name,
        full_code=full_code,
        selection=payload.selection,
        question=payload.question,
        language_mode=payload.language_mode,
    )


@router.post("/{workspace_id}/ai/optimize")
async def ai_optimize_selection(
    workspace_id: UUID,
    payload: AIOptimizeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Analyze selected code for security, efficiency, and clean-code improvements.
    Returns a proposed diff/full file that MUST be accepted or rejected by the user.
    """
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    files_map = await _read_workspace_files_map(ws)
    target = _resolve_workspace_file(Path(ws.files_path), payload.filename)
    full_code = files_map.get(target.name, "")
    return await workspace_ai.optimize_selection(
        language=ws.lab.language,
        filename=target.name,
        full_code=full_code,
        selection=payload.selection,
        focus=payload.focus,
    )


@router.post("/{workspace_id}/ai/auto-fix")
async def ai_auto_fix(
    workspace_id: UUID,
    payload: AIAutoFixRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Auto-Fix Mode: inspects source code, compiler diagnostics, command-line stdout/stderr,
    SQL errors, and schema via grounded helper tools and proposes a fix requiring user Accept/Reject.
    """
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    files_map = await _read_workspace_files_map(ws)
    target = _resolve_workspace_file(Path(ws.files_path), payload.active_file)
    db_state = None
    if ws.db_name and ws.db_user and ws.db_password:
        db_state = await sandbox_db_manager.inspect_database_state(
            ws.db_name, ws.db_user, ws.db_password
        )
    return await workspace_ai.auto_fix(
        language=ws.lab.language,
        files_map=files_map,
        active_file=target.name,
        diagnostics=payload.diagnostics,
        terminal_stdout=payload.terminal_stdout,
        terminal_stderr=payload.terminal_stderr,
        sql_error=payload.sql_error,
        db_state=db_state,
    )


@router.post("/{workspace_id}/ai/chat")
async def ai_chat(
    workspace_id: UUID,
    payload: AIChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Context-window file chatbot with optional CLI/terminal error access and
    Accept/Reject proposed code/documentation edits.
    """
    ws = await _get_owned_workspace(workspace_id, current_user, db)
    all_files = await _read_workspace_files_map(ws)

    # Filter strictly to safe workspace files chosen for context window
    selected_map: Dict[str, str] = {}
    for fname in payload.selected_files:
        safe = validate_safe_filename(fname)
        if safe in all_files:
            selected_map[safe] = all_files[safe]
    if not selected_map and payload.active_file and payload.active_file in all_files:
        selected_map[payload.active_file] = all_files[payload.active_file]

    db_state = None
    if ws.db_name and ws.db_user and ws.db_password:
        db_state = await sandbox_db_manager.inspect_database_state(
            ws.db_name, ws.db_user, ws.db_password
        )

    return await workspace_ai.chat(
        language=ws.lab.language,
        selected_files=selected_map,
        active_file=payload.active_file,
        selection=payload.selection,
        message=payload.message,
        history=[{"role": m.role, "content": m.content} for m in payload.history],
        include_terminal=payload.include_terminal,
        terminal_stdout=payload.terminal_stdout,
        terminal_stderr=payload.terminal_stderr,
        diagnostics=payload.diagnostics,
        sql_error=payload.sql_error,
        db_state=db_state,
        language_mode=payload.language_mode,
    )
