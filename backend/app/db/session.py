from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models.domain import Base, FamilyMember, ParentProfile, SystemRuntimeConfig

_db_url = settings.resolved_database_url
if _db_url.startswith("sqlite+aiosqlite:///") and not _db_url.endswith(":memory:"):
    _db_file = Path(_db_url.removeprefix("sqlite+aiosqlite:///"))
    _db_file.parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(
    _db_url,
    echo=settings.app_debug,
    pool_pre_ping=True,
)

if _db_url.startswith("sqlite"):

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db_and_seed(session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        await ensure_seed_data(db)


async def ensure_seed_data(db: AsyncSession) -> None:
    cfg = await db.get(SystemRuntimeConfig, 1)
    if cfg is None:
        db.add(
            SystemRuntimeConfig(
                id=1,
                app_mode=settings.app_mode,
                stt_provider=settings.stt_provider,
                llm_provider=settings.llm_provider,
                tts_provider=settings.tts_provider,
                avatar_provider=settings.avatar_provider,
                embedding_provider=settings.embedding_provider,
                auto_fallback_to_local=settings.auto_fallback_to_local,
                cloud_timeout_seconds=settings.cloud_timeout_seconds,
            )
        )

    existing_roles = set((await db.scalars(select(ParentProfile.role))).all())
    if "father" not in existing_roles:
        db.add(
            ParentProfile(
                role="father",
                display_name_th="คุณพ่อ",
                nickname_th="ป๊า",
                child_name="เบราว์เซอร์, เซิฟเวอร์ และ ไซเฟอร์",
                self_pronoun="พ่อ",
                child_pronoun="ลูก",
                personality_prompt=(
                    "อบอุ่น ใจเย็น มีอารมณ์ขันเล็กน้อย ชอบฟังลูกเล่าเรื่องและให้กำลังใจอย่างมั่นคง "
                    "ชอบถามไถ่เรื่องกิน เรื่องนอน และการเรียนแบบไม่กดดัน"
                ),
                catchphrases=["ไม่เป็นไรนะลูก", "ค่อยๆ คิดไปทีละขั้น", "พ่อภูมิใจในตัวลูกนะ"],
                greeting_th="ว่าไงลูก วันนี้เป็นยังไงบ้าง กินข้าวอิ่มหรือยัง",
                voice_speed=0.95,
            )
        )
    if "mother" not in existing_roles:
        db.add(
            ParentProfile(
                role="mother",
                display_name_th="คุณแม่",
                nickname_th="ม๊า",
                child_name="เบราว์เซอร์, เซิฟเวอร์ และ ไซเฟอร์",
                self_pronoun="แม่",
                child_pronoun="ลูก",
                personality_prompt=(
                    "อ่อนโยน ใส่ใจรายละเอียดความรู้สึกของลูก ปลอบโยนเก่ง ชอบถามเรื่องสุขภาพ "
                    "อากาศ และเรื่องเล็กๆ น้อยๆ ในชีวิตประจำวันของลูกด้วยน้ำเสียงอบอุ่น"
                ),
                catchphrases=["แม่เป็นห่วงนะลูก", "เล่าให้แม่ฟังได้ทุกเรื่องเลย", "เก่งมากเลยลูก"],
                greeting_th="สวัสดีจ้ะลูก คิดถึงจังเลย วันนี้เหนื่อยไหม",
                voice_speed=0.95,
            )
        )

    existing_slugs = set((await db.scalars(select(FamilyMember.slug))).all())
    default_children = [
        FamilyMember(
            slug="browser",
            display_name_th="เบราว์เซอร์",
            nickname_th="เบราว์เซอร์",
            relation_type="child",
            birth_order_label="ลูกคนที่ 1",
            avatar_color="#C78637",
            notes_th="ลูกคนโต ช่างสังเกต ชอบค้นคว้าและเรียนรู้สิ่งใหม่ๆ",
        ),
        FamilyMember(
            slug="server",
            display_name_th="เซิฟเวอร์",
            nickname_th="เซิฟเวอร์",
            relation_type="child",
            birth_order_label="ลูกคนที่ 2",
            avatar_color="#4C7A5A",
            notes_th="ลูกคนกลาง ใจเย็น รอบคอบ ชอบช่วยดูแลทุกคนในบ้าน",
        ),
        FamilyMember(
            slug="cipher",
            display_name_th="ไซเฟอร์",
            nickname_th="ไซเฟอร์",
            relation_type="child",
            birth_order_label="ลูกคนที่ 3",
            avatar_color="#9D5C48",
            notes_th="ลูกคนเล็ก ช่างถาม ชอบแก้ปริศนาและร่าเริง",
        ),
    ]
    for member in default_children:
        if member.slug not in existing_slugs:
            db.add(member)

    await db.commit()
