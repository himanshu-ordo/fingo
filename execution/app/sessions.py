"""Preview sessions: the files of a website, kept in memory for a short time.

Losing them is harmless. Django has the files, and the page asks for a new session.
"""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field

IDLE_SECONDS = 30 * 60
# Django's links to images live a little longer than this.
LONGEST_SECONDS = 2 * 60 * 60
MAX_TOTAL_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class SiteFile:
    """Has text, or a link to where the file is stored."""

    content_type: str
    content: str | None = None
    link: str | None = None


@dataclass
class Session:
    project_id: str
    token: str
    files: dict[str, SiteFile]
    size: int
    ends_at: float
    used_at: float
    revision: int = 1


@dataclass
class Sessions:
    """One session per project. All of this runs on one event loop, so it needs no locks."""

    clock: Callable[[], float] = time.monotonic
    _by_project: dict[str, Session] = field(default_factory=dict)
    _by_token: dict[str, Session] = field(default_factory=dict)

    def save(self, project_id: str, files: dict[str, SiteFile]) -> Session:
        """Start a session, or show new files in the running one under the same address."""
        self.clean()
        old = self._by_project.get(project_id)
        now = self.clock()
        session = Session(
            project_id=project_id,
            # Whoever has this can see the website, so nobody must be able to guess it.
            token=old.token if old else secrets.token_urlsafe(32),
            files=files,
            size=sum(len((file.content or "").encode()) for file in files.values()),
            ends_at=now + LONGEST_SECONDS,
            used_at=now,
            revision=old.revision + 1 if old else 1,
        )
        self._by_project[project_id] = self._by_token[session.token] = session
        self._make_room(session)
        return session

    def get(self, token: str) -> Session | None:
        session = self._by_token.get(token)
        if not session or self._is_over(session):
            return None
        session.used_at = self.clock()
        return session

    def close(self, project_id: str) -> None:
        session = self._by_project.pop(project_id, None)
        if session:
            del self._by_token[session.token]

    def clean(self) -> int:
        """Forget all sessions that are over. Returns how many."""
        over = [one.project_id for one in self._by_project.values() if self._is_over(one)]
        for project_id in over:
            self.close(project_id)
        return len(over)

    def __len__(self) -> int:
        return len(self._by_project)

    def _is_over(self, session: Session) -> bool:
        now = self.clock()
        return now >= session.ends_at or now >= session.used_at + IDLE_SECONDS

    def _make_room(self, keep: Session) -> None:
        total = sum(one.size for one in self._by_project.values())
        for session in sorted(self._by_project.values(), key=lambda one: one.used_at):
            if total <= MAX_TOTAL_BYTES:
                return
            if session is not keep:
                total -= session.size
                self.close(session.project_id)
