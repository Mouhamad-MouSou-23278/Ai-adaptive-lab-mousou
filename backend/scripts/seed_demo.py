"""
Idempotent Hackathon & Presentation Demo Seeder (`scripts/seed_demo.py`):
Creates realistic presentation accounts, Java OOP + PostgreSQL Course Blueprint,
approved bilingual (EN + AR) lessons, Virtual Lab linked to KCs, ready Workspace files,
5-format diagnostic assessment, and distinct Student A (struggling visual learner) vs
Student B (advanced accelerated learner) adaptive benchmark trajectories.

Usage:
    cd backend
    .venv\\Scripts\\python.exe -m scripts.seed_demo
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.future import select

from app.core.database import AsyncSessionLocal, init_db
from app.core.security import get_password_hash
from app.models.adaptive import (
    Course,
    KnowledgeComponent,
    Lesson,
    LessonVersion,
)
from app.models.lab import Lab
from app.models.user import User, UserRole
from app.models.workspace import Workspace
from app.modules.adaptive_engine.service import adaptive_engine_service
from app.modules.course_model.schemas import (
    BlueprintCreateRequest,
    CoursePolicies,
    KnowledgeComponentIn,
    ObjectiveIn,
)
from app.modules.course_model.service import course_blueprint_service
from app.modules.diagnostics.service import diagnostics_service
from app.modules.learner.schemas import LearnerProfileUpdate
from app.modules.learner.service import learner_service
from app.modules.learning_analytics.collector import learning_event_collector
from app.modules.lesson_authoring.schemas import LessonContentTemplate, LessonGenerateRequest
from app.modules.lesson_authoring.service import lesson_authoring_service


async def _ensure_user(db, email: str, full_name: str, password: str, role: UserRole) -> User:
    res = await db.execute(select(User).where(User.email == email))
    u = res.scalar_one_or_none()
    if u is None:
        u = User(
            email=email,
            hashed_password=get_password_hash(password),
            full_name=full_name,
            role=role,
            is_active=True,
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)
    else:
        u.hashed_password = get_password_hash(password)
        u.role = role
        u.full_name = full_name
        await db.commit()
        await db.refresh(u)
    return u


async def seed_all() -> dict:
    await init_db()
    async with AsyncSessionLocal() as db:
        # 1. Accounts (main test account + Student A + Student B)
        demo_user = await _ensure_user(
            db, "test@gmail.com", "Dr. Showcase (Demo Admin)", "test23278", UserRole.admin
        )
        student_a = await _ensure_user(
            db, "student_a@labcloud.edu", "Student A (Amina - Visual Beginner)", "test23278", UserRole.student
        )
        student_b = await _ensure_user(
            db, "student_b@labcloud.edu", "Student B (Karim - Accelerated OOP)", "test23278", UserRole.student
        )

        # Learner profiles tailored per research-grounded SRL dimensions
        await learner_service.update_profile(
            db,
            demo_user.id,
            LearnerProfileUpdate(
                experience_level="intermediate",
                preferred_explanation_style="step_by_step",
                preferred_hint_style="guided_socratic",
                goals="Demonstrate Adaptive Java OOP + PostgreSQL Labs",
                daily_target_minutes=45,
                privacy_acknowledged=True,
                prior_programming_experience="oop_familiar",
                sql_familiarity="basic_select",
                preferred_language_mode="bilingual",
                learning_style_pattern="visual_traces",
                help_seeking_pattern="balanced",
            ),
        )
        await learner_service.update_profile(
            db,
            student_a.id,
            LearnerProfileUpdate(
                experience_level="beginner",
                preferred_explanation_style="visual_analogy",
                preferred_hint_style="guided_socratic",
                goals="Master Java OOP Classes & PostgreSQL JDBC without syntax frustration",
                daily_target_minutes=60,
                privacy_acknowledged=True,
                prior_programming_experience="basics",
                sql_familiarity="none",
                preferred_language_mode="bilingual",
                learning_style_pattern="visual_traces",
                help_seeking_pattern="early_hints",
            ),
        )
        await learner_service.update_profile(
            db,
            student_b.id,
            LearnerProfileUpdate(
                experience_level="intermediate",
                preferred_explanation_style="code_first",
                preferred_hint_style="error_pointer",
                goals="Build fast secure PreparedStatement DAOs in Java",
                daily_target_minutes=30,
                privacy_acknowledged=True,
                prior_programming_experience="oop_familiar",
                sql_familiarity="joins_ddl",
                preferred_language_mode="en",
                learning_style_pattern="worked_examples",
                help_seeking_pattern="independent",
            ),
        )

        # 2. Seed Adaptive Java OOP + PostgreSQL Course (if not already present)
        c_res = await db.execute(select(Course).where(Course.code == "CS201-ADAPT"))
        course = c_res.scalar_one_or_none()
        if course is None:
            bp = await course_blueprint_service.create_blueprint(
                db,
                instructor_id=demo_user.id,
                payload=BlueprintCreateRequest(
                    code="CS201-ADAPT",
                    title="Java OOP & PostgreSQL Practical Lab",
                    description="Hands-on adaptive course bridging Java encapsulation, PostgreSQL CRUD queries, and secure JDBC integration.",
                    language="java",
                    policies=CoursePolicies(
                        allow_full_solutions=False,
                        attempt_before_hint=1,
                        max_hints_per_lesson=3,
                        required_objective_codes=["LO1", "LO2"],
                    ),
                    objectives=[
                        ObjectiveIn(
                            code="LO1",
                            title="Design Encapsulated Java OOP Classes",
                            description="Model objects with private fields, validated constructors, and cohesive methods.",
                            order_index=0,
                            is_required=True,
                        ),
                        ObjectiveIn(
                            code="LO2",
                            title="Query & Persist PostgreSQL Data Safely via JDBC",
                            description="Write SELECT/ORDER BY/INSERT SQL and bind parameters safely using PreparedStatement.",
                            order_index=1,
                            is_required=True,
                        ),
                    ],
                    knowledge_components=[
                        KnowledgeComponentIn(
                            kc_key="java_syntax_types",
                            name="Java Loops, Types & Diagnostics",
                            description="Primitive control flow, iteration, and reading javac error lines.",
                            objective_code="LO1",
                            difficulty=1,
                            prerequisites=[],
                            order_index=0,
                        ),
                        KnowledgeComponentIn(
                            kc_key="java_oop_classes",
                            name="Classes, Constructors & Encapsulation",
                            description="Private state invariants, constructors, and multi-file Java design.",
                            objective_code="LO1",
                            difficulty=2,
                            prerequisites=["java_syntax_types"],
                            order_index=1,
                        ),
                        KnowledgeComponentIn(
                            kc_key="sql_relational_crud",
                            name="PostgreSQL Schema & CRUD Queries",
                            description="Tables, WHERE filtering, ORDER BY sorting, and joins.",
                            objective_code="LO2",
                            difficulty=3,
                            prerequisites=["java_syntax_types"],
                            order_index=2,
                        ),
                        KnowledgeComponentIn(
                            kc_key="java_jdbc_integration",
                            name="Java JDBC PreparedStatement Persistence",
                            description="Parameterized SQL updates & ResultSet iteration without SQL injection.",
                            objective_code="LO2",
                            difficulty=4,
                            prerequisites=["java_oop_classes", "sql_relational_crud"],
                            order_index=3,
                        ),
                    ],
                ),
            )
            course_id = uuid.UUID(bp.id)
        else:
            course_id = course.id
            bp = await course_blueprint_service.get_blueprint(db, course_id)

        kcs_by_key = {k.kc_key: k for k in bp.knowledge_components}

        # 3. Create & approve Bilingual Lessons for all 4 KCs if missing
        lesson_templates = {
            "java_syntax_types": (
                "Java Control Flow & Compiler Precision",
                LessonContentTemplate(
                    overview="Before writing OOP classes, verify loop conditions cleanly and interpret javac compiler diagnostics by exact line number.",
                    key_concepts=[
                        {"heading": "Loop Accumulation", "explanation": "Trace loop variables (`i`, `total`) iteration by iteration in the Visual Tracer."},
                        {"heading": "Compiler Semicolons", "explanation": "Every Java statement requires a `;` — javac reports the exact line number where syntax stops."},
                    ],
                    code_example_title="Even Sum Accumulator",
                    code_example="public class LoopTrace {\n    public static void main(String[] args) {\n        int total = 0;\n        for (int i = 1; i <= 4; i++) {\n            if (i % 2 == 0) total += i;\n        }\n        System.out.println(\"Total: \" + total);\n    }\n}",
                    sql_example=None,
                    common_pitfalls=["Off-by-one `<` vs `<=` loop boundaries", "Missing trailing `;`"],
                    practice_prompt="Run LoopTrace inside the Step-by-Step Visual Tracer and verify when `total` becomes 6.",
                    alternative_explanation="Imagine stepping through each ticket on a scoreboard one tick at a time — watch stack variables update live.",
                ),
                {
                    "overview": "قبل بناء الأصناف البرمجية، من الضروري تتبع الحلقات الشرطية بدقة وفهم رسائل مترجم جافا حسب رقم السطر.",
                    "key_concepts": [
                        {"heading": "تتبع الحلقات والمتغيرات", "explanation": "راقب تغيّر قيم `i` و `total` في كل دورة باستخدام المحاكي البصري."},
                        {"heading": "قراءة أخطاء المترجم", "explanation": "تنتهي كل تعليمة في جافا بفاصلة منقوطة `;` ويحدد `javac` السطر الدقيق عند نسيانها."},
                    ],
                    "code_example_title": "مثال حساب مجموع الأعداد الزوجية",
                    "code_example": "public class LoopTrace {\n    public static void main(String[] args) {\n        int total = 0;\n        for (int i = 1; i <= 4; i++) {\n            if (i % 2 == 0) total += i;\n        }\n        System.out.println(\"Total: \" + total);\n    }\n}",
                    "sql_example": None,
                    "common_pitfalls": ["أخطاء حدود الحلقة `<` بدل `<=`", "نسيان الفاصلة المنقوطة `;`"],
                    "practice_prompt": "افتح أداة التتبع البصري وشاهد متى تصبح قيمة `total` مساوية لـ 6.",
                    "alternative_explanation": "تخيل جدولاً يحدّث خانة المجموع في كل خطوة عند مرور الرقم الزوجي.",
                },
            ),
            "java_oop_classes": (
                "OOP Encapsulation, Constructors & Heap Memory",
                LessonContentTemplate(
                    overview="Encapsulation protects object invariants using `private` fields and validated public methods/constructors.",
                    key_concepts=[
                        {"heading": "Private Fields vs Public API", "explanation": "Declare state fields `private` so invalid balances or negative ages cannot bypass validation."},
                        {"heading": "Constructors & Heap References", "explanation": "`new BankAccount(150)` allocates an object in Heap memory and binds its reference to the Stack variable."},
                    ],
                    code_example_title="Encapsulated BankAccount Class",
                    code_example="public class BankAccount {\n    private double balance;\n    public BankAccount(double initial) {\n        if (initial < 0) throw new IllegalArgumentException();\n        this.balance = initial;\n    }\n    public void deposit(double amt) { if (amt > 0) this.balance += amt; }\n    public double getBalance() { return balance; }\n}",
                    sql_example=None,
                    common_pitfalls=["Leaving fields `public` allowing unchecked mutation", "Forgetting `this.` parameter shadowing"],
                    practice_prompt="Instantiate two BankAccount objects in the Virtual Lab and observe distinct Heap objects in the Visualizer.",
                    alternative_explanation="A `private` field works like a locked bank vault: callers must walk through the teller window (`deposit`/`getBalance`), never reach into the vault directly.",
                ),
                {
                    "overview": "مبدأ التغليف (Encapsulation) يحمي بيانات الكائن عبر جعل الحقول `private` وتوفير مُنشئ (Constructor) ودوال آمنة للتحقق من القيم.",
                    "key_concepts": [
                        {"heading": "الحقول الخاصة مقابل الواجهة العامة", "explanation": "استخدام `private` يمنع تعديل الرصيد بشكل عشوائي من خارج الصنف."},
                        {"heading": "المُنشئ والذاكرة Heap", "explanation": "الأمر `new BankAccount(150)` ينشئ كائناً في ذاكرة Heap ويربط مرجعه بمتغير في Stack."},
                    ],
                    "code_example_title": "مثال صنف BankAccount المغلف",
                    "code_example": "public class BankAccount {\n    private double balance;\n    public BankAccount(double initial) {\n        if (initial < 0) throw new IllegalArgumentException();\n        this.balance = initial;\n    }\n    public void deposit(double amt) { if (amt > 0) this.balance += amt; }\n    public double getBalance() { return balance; }\n}",
                    "sql_example": None,
                    "common_pitfalls": ["جعل الحقول `public` مما يكسر حماية البيانات", "نسيان `this.` عند تطابق أسماء المعاملات"],
                    "practice_prompt": "أنشئ كائنين في المختبر الافتراضي وشاهد كيف ينفصل كل كائن في الذاكرة عبر المتتبع المرئي.",
                    "alternative_explanation": "فكّر في `private` كخزنة محمية لا يمكن التعديل عليها إلا عبر بوابة تتحقق من الشروط.",
                },
            ),
            "sql_relational_crud": (
                "PostgreSQL Schemas, Filtering & Sorting",
                LessonContentTemplate(
                    overview="Design structured PostgreSQL tables and query them deterministically through FROM -> WHERE -> ORDER BY -> SELECT execution stages.",
                    key_concepts=[
                        {"heading": "Declarative Stage Order", "explanation": "PostgreSQL reads `FROM`, filters via `WHERE`, sorts via `ORDER BY`, then projects `SELECT` columns."},
                        {"heading": "Constraints & Keys", "explanation": "`SERIAL PRIMARY KEY` and `NOT NULL` prevent corrupt relational rows before application code runs."},
                    ],
                    code_example_title="SQL Filtering & Ordering Query",
                    code_example="-- Paste into PostgreSQL Console or Visual Tracer:\nSELECT full_name, major, gpa\nFROM students\nWHERE gpa >= 3.5\nORDER BY gpa DESC;",
                    sql_example="CREATE TABLE IF NOT EXISTS students (\n    id SERIAL PRIMARY KEY,\n    full_name VARCHAR(100) NOT NULL,\n    gpa NUMERIC(3,2) DEFAULT 3.50\n);\nSELECT full_name, gpa FROM students WHERE gpa >= 3.5 ORDER BY gpa DESC;",
                    common_pitfalls=["Sorting ascending (`ASC`) when highest-first (`DESC`) is required", "Putting aliases before `WHERE` evaluation"],
                    practice_prompt="Run the SQL query inside the Virtual Lab PostgreSQL Studio and animate query stages in Visual Trace.",
                    alternative_explanation="Imagine filtering a stack of student index cards: first remove GPA < 3.5, then sort remaining cards tallest-GPA on top.",
                ),
                {
                    "overview": "تصميم جداول PostgreSQL واسترجاع البيانات وفق ترتيب مراحل التنفيذ المنطقي: FROM ثم WHERE ثم ORDER BY ثم SELECT.",
                    "key_concepts": [
                        {"heading": "ترتيب مراحل تنفيذ الاستعلام", "explanation": "يقرأ PostgreSQL الجدول أولاً في `FROM`، ثم يصفّي الصفوف في `WHERE`، ثم يرتّبها في `ORDER BY`."},
                        {"heading": "القيود والمفاتيح", "explanation": "تضمن `PRIMARY KEY` و `NOT NULL` سلامة البيانات داخل القاعدة."},
                    ],
                    "code_example_title": "استعلام تصفية وترتيب الطلاب",
                    "code_example": "SELECT full_name, major, gpa\nFROM students\nWHERE gpa >= 3.5\nORDER BY gpa DESC;",
                    "sql_example": "SELECT full_name, gpa FROM students WHERE gpa >= 3.5 ORDER BY gpa DESC;",
                    "common_pitfalls": ["نسيان `DESC` عند طلب الترتيب التنازلي", "أخطاء شروط التصفية"],
                    "practice_prompt": "شغّل الاستعلام في تبويب SQL وشاهد مراحل الفلترة والترتيب خطوة بخطوة.",
                    "alternative_explanation": "تخيل فرز بطاقات الطلاب: نستبعد أولاً من معدله أقل من 3.5 ثم نرتب البطاقات الباقية من الأعلى للأدنى.",
                },
            ),
            "java_jdbc_integration": (
                "Java + JDBC Parameterized Queries & Try-with-Resources",
                LessonContentTemplate(
                    overview="Connect Java OOP models cleanly to your isolated PostgreSQL 16 sandbox using `PreparedStatement` binding and auto-closed resources.",
                    key_concepts=[
                        {"heading": "SQL Injection Defense", "explanation": "Use `?` placeholders (`conn.prepareStatement(\"INSERT INTO ... VALUES (?, ?)\")`) — never concatenate strings."},
                        {"heading": "Try-With-Resources", "explanation": "Always wrap `Connection`, `PreparedStatement`, and `ResultSet` in `try (...)` to prevent connection leaks."},
                    ],
                    code_example_title="Secure JDBC DAO Pattern",
                    code_example="try (Connection conn = DriverManager.getConnection(url, user, pass);\n     PreparedStatement ps = conn.prepareStatement(\"INSERT INTO students(full_name, gpa) VALUES (?, ?)\")) {\n    ps.setString(1, name);\n    ps.setDouble(2, gpa);\n    ps.executeUpdate();\n}",
                    sql_example="SELECT id, full_name, gpa FROM students ORDER BY id;",
                    common_pitfalls=["Concatenating variables directly with `+ name` (SQL injection risk)", "Hardcoding DB passwords instead of reading `System.getenv(...)`"],
                    practice_prompt="Use the Java + PostgreSQL Virtual Lab to insert a record safely and verify live table updates.",
                    alternative_explanation="Placeholders `?` separate SQL code structure from user data — like filling typed boxes on a bank form rather than rewriting the form.",
                ),
                {
                    "overview": "ربط كائنات جافا بقاعدة PostgreSQL بأمان عبر `PreparedStatement` وإغلاق الموارد تلقائياً باستخدام `try-with-resources`.",
                    "key_concepts": [
                        {"heading": "الحماية من ثغرة SQL Injection", "explanation": "استخدم دائماً معاملات `?` مع `setString` و `setDouble` بدلاً من دمج النصوص بعلامة `+`."},
                        {"heading": "إدارة الموارد التلقائية", "explanation": "كتلة `try (...)` تضمن إغلاق الاتصال و `PreparedStatement` تلقائياً حتى عند حدوث خطأ."},
                    ],
                    "code_example_title": "نمط JDBC الآمن لإدخال البيانات",
                    "code_example": "try (Connection conn = DriverManager.getConnection(url, user, pass);\n     PreparedStatement ps = conn.prepareStatement(\"INSERT INTO students(full_name, gpa) VALUES (?, ?)\")) {\n    ps.setString(1, name);\n    ps.setDouble(2, gpa);\n    ps.executeUpdate();\n}",
                    "sql_example": "SELECT id, full_name, gpa FROM students ORDER BY id;",
                    "common_pitfalls": ["دمج المتغيرات داخل نص SQL مباشرة", "كتابة كلمة المرور داخل الكود بدلاً من متغيرات البيئة"],
                    "practice_prompt": "جرّب هذا النمط داخل المختبر الافتراضي ثم اضغط على Refresh DB لمشاهدة الصف الجديد في الجدول.",
                    "alternative_explanation": "رمز `?` يفصل بنية الأمر عن البيانات المدخلة تماماً مثل الخانات المحددة في نموذج رسمي.",
                },
            ),
        }

        existing_lessons = {
            l.kc_id: l
            for l in (await db.execute(select(Lesson).where(Lesson.course_id == course_id))).scalars().all()
        }
        for kc_key, (lsn_title, tmpl, ar_dict) in lesson_templates.items():
            kc = kcs_by_key[kc_key]
            kc_uuid = uuid.UUID(kc.id)
            if kc_uuid not in existing_lessons:
                lsn_out = await lesson_authoring_service.generate_or_create_lesson(
                    db,
                    LessonGenerateRequest(
                        course_id=str(course_id),
                        kc_id=kc.id,
                        title=lsn_title,
                        include_sql=tmpl.sql_example is not None,
                        manual_content=tmpl,
                    ),
                )
                ver_id = uuid.UUID(lsn_out.versions[0].id)
                await lesson_authoring_service.approve_version(
                    db, uuid.UUID(lsn_out.id), ver_id, demo_user.id
                )
                v_row = (await db.execute(select(LessonVersion).where(LessonVersion.id == ver_id))).scalar_one()
                v_row.ar_content_json = ar_dict
                await db.commit()

        # 4. Provision CS201-PG Virtual Lab & map it to KCs + create Workspace for test@gmail.com
        l_res = await db.execute(select(Lab).where(Lab.course_code == "CS201-PG"))
        lab = l_res.scalar_one_or_none()
        if lab is None:
            from app.models.lab import LabStatus
            init_sql = (
                "CREATE TABLE IF NOT EXISTS students (\n"
                "    id SERIAL PRIMARY KEY,\n"
                "    full_name VARCHAR(100) NOT NULL,\n"
                "    major VARCHAR(60) DEFAULT 'Computer Science',\n"
                "    gpa NUMERIC(3,2) DEFAULT 3.50\n"
                ");\n"
                "INSERT INTO students (full_name, major, gpa) VALUES\n"
                "    ('Amina Al-Mansoor', 'Software Engineering', 3.90),\n"
                "    ('Karim Haddad', 'Computer Science', 3.75),\n"
                "    ('Layla Mansour', 'Data Engineering', 3.20);\n"
            )
            raw_cfg = {
                "course_name": "Java OOP + PostgreSQL Showcase Lab",
                "course_code": "CS201-PG",
                "language": "java",
                "runtime_version": "21",
                "template_id": "java-postgres-v1",
                "project_structure": "multi_file",
                "start_file": "Main.java",
                "stdin_required": True,
                "persistent_workspace": True,
                "dependencies": ["postgresql-jdbc"],
                "network_access": False,
                "database_enabled": True,
                "database_engine": "postgresql",
                "init_sql": init_sql,
            }
            lab = Lab(
                instructor_id=demo_user.id,
                course_name=raw_cfg["course_name"],
                course_code=raw_cfg["course_code"],
                template_id=raw_cfg["template_id"],
                language=raw_cfg["language"],
                runtime_version=raw_cfg["runtime_version"],
                project_structure=raw_cfg["project_structure"],
                start_file=raw_cfg["start_file"],
                stdin_required=True,
                persistent_workspace=True,
                dependencies=["postgresql-jdbc"],
                network_access=False,
                database_enabled=True,
                database_engine="postgresql",
                init_sql=init_sql,
                config_json=raw_cfg,
                status=LabStatus.active,
            )
            db.add(lab)
            await db.commit()
            await db.refresh(lab)

        await course_blueprint_service.map_lab_to_kcs(
            db, lab.id, [k.id for k in bp.knowledge_components]
        )

        # Ensure starter diagnostic exists
        await diagnostics_service.ensure_starter_diagnostic(db, course_id)

        # Ensure workspace exists for demo_user so IDE showcase works in 1 click
        ws_res = await db.execute(
            select(Workspace).where(Workspace.student_id == demo_user.id, Workspace.lab_id == lab.id)
        )
        ws = ws_res.scalar_one_or_none()
        if ws is None:
            from app.api.routes.workspaces import _starter_files_for_lab
            ws_uuid = uuid.uuid4()
            ws_dir = Path("./workspaces") / str(ws_uuid)
            ws_dir.mkdir(parents=True, exist_ok=True)
            starter = _starter_files_for_lab(
                lab.language,
                lab.start_file,
                lab.stdin_required,
                bool(lab.database_enabled),
                lab.init_sql,
            )
            total_sz = 0
            for fname, content in starter.items():
                fp = ws_dir / fname
                fp.write_text(content, encoding="utf-8")
                total_sz += fp.stat().st_size
            ws = Workspace(
                id=ws_uuid,
                student_id=demo_user.id,
                lab_id=lab.id,
                files_path=str(ws_dir),
                total_size_bytes=total_sz,
            )
            db.add(ws)
            await db.commit()
            await db.refresh(ws)

            # ── Inject full Library System OOP demo files (for Animation Studio) ──
            _LIBRARY_SYSTEM_FILES = {
                "LibraryItem.java": (
                    "// Abstract base class: LibraryItem\n"
                    "public abstract class LibraryItem {\n"
                    "    protected String title;\n"
                    "    protected String isbn;\n"
                    "    protected boolean checkedOut = false;\n\n"
                    "    public LibraryItem(String title, String isbn) {\n"
                    "        this.title = title;\n"
                    "        this.isbn = isbn;\n"
                    "    }\n\n"
                    "    public abstract String getType();\n\n"
                    "    public void checkOut() { this.checkedOut = true; }\n"
                    "    public void returnItem() { this.checkedOut = false; }\n"
                    "    public String getTitle() { return title; }\n"
                    "    public String getIsbn()  { return isbn; }\n"
                    "}\n"
                ),
                "Borrowable.java": (
                    "// Interface: Borrowable\n"
                    "public interface Borrowable {\n"
                    "    void borrow(Member member);\n"
                    "    void returnItem();\n"
                    "}\n"
                ),
                "Member.java": (
                    "// Member entity\n"
                    "public class Member {\n"
                    "    private int id;\n"
                    "    private String name;\n\n"
                    "    public Member(int id, String name) {\n"
                    "        this.id = id;\n"
                    "        this.name = name;\n"
                    "    }\n\n"
                    "    public int getId()     { return id; }\n"
                    "    public String getName(){ return name; }\n"
                    "}\n"
                ),
                "Book.java": (
                    "// Book extends LibraryItem implements Borrowable\n"
                    "public class Book extends LibraryItem implements Borrowable {\n"
                    "    private String author;\n"
                    "    private Member borrowedBy;\n\n"
                    "    public Book(String title, String isbn, String author) {\n"
                    "        super(title, isbn);\n"
                    "        this.author = author;\n"
                    "    }\n\n"
                    "    @Override\n"
                    "    public String getType() { return \"Book\"; }\n\n"
                    "    @Override\n"
                    "    public void borrow(Member m) {\n"
                    "        this.checkedOut = true;\n"
                    "        this.borrowedBy = m;\n"
                    "    }\n\n"
                    "    @Override\n"
                    "    public void returnItem() {\n"
                    "        this.checkedOut = false;\n"
                    "        this.borrowedBy = null;\n"
                    "    }\n\n"
                    "    public String getAuthor() { return author; }\n"
                    "    public Member getBorrowedBy() { return borrowedBy; }\n"
                    "}\n"
                ),
                "LibraryDAO.java": (
                    "import java.sql.*;\n\n"
                    "// JDBC Data Access Object for Book persistence\n"
                    "public class LibraryDAO {\n"
                    "    public void insertBook(Book b) {\n"
                    "        String url  = System.getenv(\"JDBC_URL\");\n"
                    "        String user = System.getenv(\"DB_USER\");\n"
                    "        String pass = System.getenv(\"DB_PASSWORD\");\n"
                    "        String sql  = \"INSERT INTO books(title,isbn,author) VALUES(?,?,?)\";\n"
                    "        try (Connection conn = DriverManager.getConnection(url, user, pass);\n"
                    "             PreparedStatement ps = conn.prepareStatement(sql)) {\n"
                    "            ps.setString(1, b.getTitle());\n"
                    "            ps.setString(2, b.getIsbn());\n"
                    "            ps.setString(3, b.getAuthor());\n"
                    "            ps.executeUpdate();\n"
                    "            System.out.println(\"Inserted: \" + b.getTitle());\n"
                    "        } catch (SQLException e) {\n"
                    "            System.err.println(\"DB error: \" + e.getMessage());\n"
                    "        }\n"
                    "    }\n"
                    "}\n"
                ),
                "Main.java": (
                    "// Library System — OOP + JDBC Demo\n"
                    "public class Main {\n"
                    "    public static void main(String[] args) {\n"
                    "        // 1. Create a Member\n"
                    "        Member amina = new Member(1, \"Amina\");\n\n"
                    "        // 2. Create Books (LibraryItem subclasses)\n"
                    "        Book cleanCode = new Book(\"Clean Code\", \"978-0132350884\", \"Robert C. Martin\");\n"
                    "        Book effJava   = new Book(\"Effective Java\", \"978-0134685991\", \"Joshua Bloch\");\n\n"
                    "        // 3. Demonstrate polymorphism + interface\n"
                    "        cleanCode.borrow(amina);\n"
                    "        System.out.println(cleanCode.getType() + \" borrowed by \" + amina.getName());\n"
                    "        System.out.println(\"Checked out: \" + cleanCode.checkedOut);\n\n"
                    "        // 4. Persist via JDBC DAO\n"
                    "        LibraryDAO dao = new LibraryDAO();\n"
                    "        dao.insertBook(cleanCode);\n"
                    "        dao.insertBook(effJava);\n\n"
                    "        // 5. Return book\n"
                    "        cleanCode.returnItem();\n"
                    "        System.out.println(\"After return — checked out: \" + cleanCode.checkedOut);\n"
                    "    }\n"
                    "}\n"
                ),
                "schema.sql": (
                    "-- Library System schema\n"
                    "CREATE TABLE IF NOT EXISTS books (\n"
                    "    id     SERIAL PRIMARY KEY,\n"
                    "    title  VARCHAR(200) NOT NULL,\n"
                    "    isbn   VARCHAR(20)  UNIQUE,\n"
                    "    author VARCHAR(100)\n"
                    ");\n\n"
                    "CREATE TABLE IF NOT EXISTS members (\n"
                    "    id   SERIAL PRIMARY KEY,\n"
                    "    name VARCHAR(100) NOT NULL\n"
                    ");\n\n"
                    "SELECT * FROM books ORDER BY id;\n"
                ),
            }
            total_sz = 0
            for fname, fcontent in _LIBRARY_SYSTEM_FILES.items():
                fp = ws_dir / fname
                fp.write_text(fcontent, encoding="utf-8")
                total_sz += fp.stat().st_size
            ws.total_size_bytes = total_sz
            await db.commit()

        # 5. Populate Student A (Struggling Visual Beginner) & Student B (Excelling OOP Learner) BKT & Event Benchmark
        await learner_service.ensure_course_states(db, student_a.id, course_id)
        await learner_service.ensure_course_states(db, student_b.id, course_id)
        await learner_service.ensure_course_states(db, demo_user.id, course_id)

        sa_events = await learning_event_collector.list_student_events(db, student_a.id, course_id, limit=5)
        if not sa_events:
            # Student A gets basics partly right, fails OOP twice (one certain_but_wrong!), triggers struggle cluster
            await adaptive_engine_service.apply_bkt_evidence(db, student_a.id, course_id, uuid.UUID(kcs_by_key["java_syntax_types"].id), is_correct=True)
            for _ in range(3):
                await adaptive_engine_service.apply_bkt_evidence(db, student_a.id, course_id, uuid.UUID(kcs_by_key["java_oop_classes"].id), is_correct=False, hint_increment=1)
                await learning_event_collector.record_event(
                    db,
                    {
                        "actor": {"id": str(student_a.id), "role": "student"},
                        "verb": "executed_code",
                        "object": {"type": "lab_execution", "id": f"seed-a-{uuid.uuid4().hex[:6]}"},
                        "result": {"success": False, "score": 0.0, "error_category": "compile_error"},
                        "context": {"course_id": str(course_id), "kc_id": kcs_by_key["java_oop_classes"].id, "language": "java"},
                        "extensions": {"x_certain_but_wrong": True, "x_misconception": "Encapsulation & visibility modifier confusion"},
                    },
                    publish_bus=False,
                )
            await adaptive_engine_service.compute_and_store_recommendation(db, student_a.id, course_id)

        sb_events = await learning_event_collector.list_student_events(db, student_b.id, course_id, limit=5)
        if not sb_events:
            # Student B demonstrates syntax, OOP, SQL, and progresses strongly in JDBC
            for key in ("java_syntax_types", "java_oop_classes", "sql_relational_crud"):
                for _ in range(4):
                    await adaptive_engine_service.apply_bkt_evidence(
                        db, student_b.id, course_id, uuid.UUID(kcs_by_key[key].id), is_correct=True
                    )
            await adaptive_engine_service.apply_bkt_evidence(db, student_b.id, course_id, uuid.UUID(kcs_by_key["java_jdbc_integration"].id), is_correct=True)
            await learning_event_collector.record_event(
                db,
                {
                    "actor": {"id": str(student_b.id), "role": "student"},
                    "verb": "completed_diagnostic",
                    "object": {"type": "assessment", "id": "seed-diag-b"},
                    "result": {"success": True, "score": 0.92},
                    "context": {"course_id": str(course_id), "language": "java"},
                    "extensions": {"x_certain_but_wrong_count": 0},
                },
                publish_bus=False,
            )
            await adaptive_engine_service.compute_and_store_recommendation(db, student_b.id, course_id)

        return {
            "demo_account": "test@gmail.com / test23278",
            "student_a": "student_a@labcloud.edu / test23278",
            "student_b": "student_b@labcloud.edu / test23278",
            "course_id": str(course_id),
            "lab_id": str(lab.id),
            "workspace_id": str(ws.id),
        }


if __name__ == "__main__":
    out = asyncio.run(seed_all())
    print("=== Hackathon Seed Complete ===")
    for k, v in out.items():
        print(f"  {k}: {v}")
