"""Optional demo data:  python -m app.seed   (idempotent)

Creates alice/bob/carol (password: Passw0rd1) and a sample project with tasks.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.models import Project, ProjectMember, Task, User

PASSWORD = "Passw0rd1"


def main() -> None:
    db = SessionLocal()
    try:
        if db.scalar(select(User.id).where(User.email == "alice@example.com")):
            print("Seed data already present - nothing to do.")
            return
        users = {n: User(name=n.title(), email=f"{n}@example.com", password_hash=hash_password(PASSWORD))
                 for n in ("alice", "bob", "carol")}
        db.add_all(users.values())
        db.flush()
        project = Project(name="Website Redesign", description="Refresh the marketing site.", owner_id=users["alice"].id)
        project.members = [ProjectMember(user_id=users[n].id) for n in ("alice", "bob")]
        db.add(project)
        db.flush()
        now = datetime.now(timezone.utc)
        rows = [
            ("Draft wireframes", "Low-fi wireframes for home and pricing.", "bob", "High", "In Progress", 3),
            ("Write copy", "Hero, features and FAQ copy.", "alice", "Medium", "Todo", 7),
            ("Set up analytics", "Track page views and conversions.", None, "Low", "Todo", 10),
            ("Choose colour palette", "Agree the brand palette.", "bob", "Medium", "Completed", -2),
        ]
        for title, desc, who, prio, status, days in rows:
            db.add(Task(project_id=project.id, title=title, description=desc, created_by=users["alice"].id,
                        assignee_id=users[who].id if who else None, priority=prio, status=status,
                        due_date=now + timedelta(days=days)))
        db.commit()
        print(f"Seeded. Log in as alice@example.com / bob@example.com / carol@example.com, password '{PASSWORD}'.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
