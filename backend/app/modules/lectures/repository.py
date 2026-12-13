"""Truy cập dữ liệu (SQL thuần) cho bài giảng, phiên ôn tập và lượt tạo đề AI.

Các bảng do backend/sql/setup.sql tạo sẵn; module không có ORM model và không migration.
Repository chỉ đọc/ghi dữ liệu, KHÔNG commit: service quyết định ranh giới transaction.
"""

import json

from sqlalchemy import text

from app.core.database import SqlRepository


class LectureCatalogRepository(SqlRepository):
    """Bài giảng -> chương -> slide -> câu hỏi trắc nghiệm (phần giáo viên quản lý)."""

    # --- Chủ sở hữu (dùng để kiểm tra quyền sửa) ---

    def lecture_owner(self, lecture_id: int) -> dict | None:
        return self._first(
            "SELECT lecturer_id, created_by FROM lectures WHERE lecturer_id = :id", id=lecture_id
        )

    def chapter_owner(self, chapter_id: int) -> dict | None:
        return self._first(
            """
            SELECT c.chapter_id, c.lecturer_id, l.created_by
            FROM chapters c JOIN lectures l ON l.lecturer_id = c.lecturer_id
            WHERE c.chapter_id = :id
            """,
            id=chapter_id,
        )

    def slide_owner(self, slide_id: int) -> dict | None:
        return self._first(
            """
            SELECT s.slide_id, s.chapter_id, l.created_by
            FROM slides s JOIN chapters c ON c.chapter_id = s.chapter_id
            JOIN lectures l ON l.lecturer_id = c.lecturer_id
            WHERE s.slide_id = :id
            """,
            id=slide_id,
        )

    def question_owner(self, question_id: int) -> dict | None:
        return self._first(
            """
            SELECT q.question_id, q.chapter_id, q.status, l.created_by
            FROM theory_questions q JOIN chapters c ON c.chapter_id = q.chapter_id
            JOIN lectures l ON l.lecturer_id = c.lecturer_id
            WHERE q.question_id = :id
            """,
            id=question_id,
        )

    # --- Tổng quan ---

    def lectures_with_owner(self) -> list[dict]:
        return self._rows(
            """
            SELECT l.lecturer_id, l.title, COALESCE(l.description, '') AS description,
                   l.created_by, COALESCE(t.fullname, u.username) AS owner_name
            FROM lectures l
            LEFT JOIN users u ON u.user_id = l.created_by
            LEFT JOIN teachers t ON t.teacher_id = l.created_by
            ORDER BY l.lecturer_id
            """,
        )

    def chapters_with_counts(self) -> list[dict]:
        return self._rows(
            """
            SELECT c.chapter_id, c.lecturer_id, c.title, c.chapter_order,
                   count(q.question_id) FILTER (WHERE q.status = 'active') AS active_count,
                   count(q.question_id) FILTER (WHERE q.status = 'hidden') AS hidden_count
            FROM chapters c LEFT JOIN theory_questions q ON q.chapter_id = c.chapter_id
            GROUP BY c.chapter_id
            ORDER BY c.chapter_order, c.chapter_id
            """,
        )

    def all_slides(self) -> list[dict]:
        return self._rows("SELECT slide_id, chapter_id, title, url FROM slides ORDER BY slide_id")

    # --- Bài giảng ---

    def insert_lecture(self, title: str, description: str, created_by: int) -> int:
        return self._rows(
            "INSERT INTO lectures (title, description, created_by) "
            "VALUES (:title, :description, :user) RETURNING lecturer_id",
            title=title,
            description=description,
            user=created_by,
        )[0]["lecturer_id"]

    def update_lecture(self, lecture_id: int, title: str, description: str) -> None:
        self._execute(
            "UPDATE lectures SET title = :title, description = :description "
            "WHERE lecturer_id = :id",
            title=title,
            description=description,
            id=lecture_id,
        )

    def delete_lecture(self, lecture_id: int) -> None:
        self._execute("DELETE FROM lectures WHERE lecturer_id = :id", id=lecture_id)

    # --- Chương ---

    def next_chapter_order(self, lecture_id: int) -> int:
        return self._rows(
            "SELECT COALESCE(max(chapter_order), 0) + 1 AS n FROM chapters WHERE lecturer_id = :id",
            id=lecture_id,
        )[0]["n"]

    def insert_chapter(self, lecture_id: int, title: str, order: int) -> int:
        return self._rows(
            "INSERT INTO chapters (lecturer_id, title, chapter_order) "
            "VALUES (:lecture, :title, :order) RETURNING chapter_id",
            lecture=lecture_id,
            title=title,
            order=order,
        )[0]["chapter_id"]

    def update_chapter(self, chapter_id: int, title: str, order: int | None) -> None:
        self._execute(
            "UPDATE chapters SET title = :title, "
            "chapter_order = COALESCE(:order, chapter_order) WHERE chapter_id = :id",
            title=title,
            order=order,
            id=chapter_id,
        )

    def delete_chapter(self, chapter_id: int) -> None:
        self._execute("DELETE FROM chapters WHERE chapter_id = :id", id=chapter_id)

    # --- Slide ---

    def insert_slide(self, chapter_id: int, title: str, url: str) -> int:
        return self._rows(
            "INSERT INTO slides (chapter_id, title, url) VALUES (:chapter, :title, :url) "
            "RETURNING slide_id",
            chapter=chapter_id,
            title=title,
            url=url,
        )[0]["slide_id"]

    def update_slide(self, slide_id: int, title: str, url: str) -> None:
        self._execute(
            "UPDATE slides SET title = :title, url = :url WHERE slide_id = :id",
            title=title,
            url=url,
            id=slide_id,
        )

    def delete_slide(self, slide_id: int) -> None:
        # Câu hỏi checkpoint của slide này không còn slide để gắn
        self._execute(
            "UPDATE theory_questions SET slide_checkpoint = NULL WHERE slide_checkpoint = :id",
            id=slide_id,
        )
        self._execute("DELETE FROM slides WHERE slide_id = :id", id=slide_id)

    def chapter_slides(self, chapter_id: int) -> list[dict]:
        return self._rows(
            "SELECT slide_id, title, url FROM slides WHERE chapter_id = :id ORDER BY slide_id",
            id=chapter_id,
        )

    # --- Đọc công khai (trang bài giảng, slide, đề ôn tập) ---

    def outline(self) -> list[dict]:
        """Mỗi dòng: một chương của bài giảng (bài giảng chưa có chương: chapter_id NULL)."""
        return self._rows(
            """
        SELECT l.lecturer_id AS lecture_id, l.title AS lecture_title, l.description,
               c.chapter_id, c.title AS chapter_title, c.chapter_order,
               (SELECT count(*) FROM slides s WHERE s.chapter_id = c.chapter_id) AS slide_count,
               (SELECT min(s.slide_id) FROM slides s WHERE s.chapter_id = c.chapter_id)
                   AS first_slide_id,
               (SELECT count(*) FROM theory_questions q
                 WHERE q.chapter_id = c.chapter_id AND q.status = 'active') AS question_count
        FROM lectures l LEFT JOIN chapters c ON c.lecturer_id = l.lecturer_id
        ORDER BY l.lecturer_id, c.chapter_order, c.chapter_id
        """
        )

    def chapter(self, chapter_id: int) -> dict | None:
        return self._first(
            """
        SELECT c.chapter_id, c.title, c.chapter_order, l.lecturer_id AS lecture_id,
               l.title AS lecture_title
        FROM chapters c JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE c.chapter_id = :id
        """,
            id=chapter_id,
        )

    def slide(self, slide_id: int) -> dict | None:
        return self._first("SELECT * FROM slides WHERE slide_id = :id", id=slide_id)

    def slide_ids(self, chapter_id: int) -> list[int]:
        found = self._rows(
            "SELECT slide_id FROM slides WHERE chapter_id = :id ORDER BY slide_id", id=chapter_id
        )
        return [r["slide_id"] for r in found]

    def checkpoint_questions(self, chapter_id: int, slide_id: int) -> list[dict]:
        """Câu hỏi gắn với slide này (hiện khi học tới slide)."""
        return self._rows(
            """
        SELECT * FROM theory_questions
        WHERE chapter_id = :chapter AND status = 'active' AND slide_checkpoint = :slide
        ORDER BY question_id
        """,
            chapter=chapter_id,
            slide=slide_id,
        )

    def other_random_questions(self, chapter_id: int, slide_id: int, limit: int) -> list[dict]:
        """Câu ngẫu nhiên của chương không gắn với slide này (dự phòng khi slide không có câu)."""
        return self._rows(
            """
        SELECT * FROM theory_questions
        WHERE chapter_id = :chapter AND status = 'active'
          AND slide_checkpoint IS DISTINCT FROM :slide
        ORDER BY random() LIMIT :limit
        """,
            chapter=chapter_id,
            slide=slide_id,
            limit=limit,
        )

    def random_questions(self, chapter_id: int, limit: int) -> list[dict]:
        return self._rows(
            """
        SELECT * FROM theory_questions
        WHERE chapter_id = :chapter AND status = 'active'
        ORDER BY random() LIMIT :limit
        """,
            chapter=chapter_id,
            limit=limit,
        )

    # --- Câu hỏi trắc nghiệm ---

    def bank_questions(self, chapter_id: int) -> list[dict]:
        return self._rows(
            "SELECT * FROM theory_questions WHERE chapter_id = :id "
            "AND status IN ('active', 'hidden') ORDER BY question_id",
            id=chapter_id,
        )

    def insert_question(self, chapter_id: int, values: dict) -> dict:
        return self._rows(
            """
            INSERT INTO theory_questions (chapter_id, content, options, correct_option, source,
                                          status, slide_checkpoint)
            VALUES (:chapter, :content, CAST(:options AS jsonb), :correct, :source, :status,
                    :checkpoint)
            RETURNING *
            """,
            chapter=chapter_id,
            **values,
        )[0]

    def update_question(self, question_id: int, values: dict) -> dict:
        return self._rows(
            """
            UPDATE theory_questions
            SET content = :content, options = CAST(:options AS jsonb),
                correct_option = :correct, source = :source, status = :status,
                slide_checkpoint = :checkpoint
            WHERE question_id = :id
            RETURNING *
            """,
            id=question_id,
            **values,
        )[0]

    def delete_question(self, question_id: int) -> None:
        self._execute("DELETE FROM theory_questions WHERE question_id = :id", id=question_id)

    def insert_ai_question(
        self, chapter_id: int, content: str, options: dict, correct: str, source: str
    ) -> list[dict]:
        return self._rows(
            """
            INSERT INTO theory_questions (chapter_id, content, options, correct_option,
                                          source, status)
            VALUES (:chapter, :content, CAST(:options AS jsonb), :correct, :source, 'ai')
            RETURNING *
            """,
            chapter=chapter_id,
            content=content,
            options=json.dumps(options, ensure_ascii=False),
            correct=correct,
            source=source,
        )


# Phiên chưa kết thúc được coi là bỏ dở khi:
#   - sinh viên đó đã bắt đầu một phiên khác sau nó (bấm "Làm đợt mới", sang chương khác...), hoặc
#   - đã bắt đầu quá IDLE_MINUTES phút mà vẫn chưa xem kết quả
IDLE_MINUTES = 30

# Cột TIMESTAMP (không múi giờ) lưu theo giờ của database -> đổi sang TIMESTAMPTZ khi đọc ra
TZ = "current_setting('TimeZone')"
STATE_SQL = f"""
    CASE WHEN s.end_at = s.start_at THEN 'abandoned'
         WHEN s.end_at IS NOT NULL THEN 'finished'
         WHEN s.start_at > LOCALTIMESTAMP - interval '{IDLE_MINUTES} minutes'
              AND NOT EXISTS (
                  SELECT 1 FROM session_revisions later
                  WHERE later.user_id = s.user_id AND later.session_id > s.session_id
              ) THEN 'in_progress'
         ELSE 'abandoned' END
"""

# Biểu thức end_at khi đóng phiên (xem RevisionSessionRepository.close)
END_FINISHED = "GREATEST(LOCALTIMESTAMP, start_at + interval '1 ms')"
END_ABANDONED = "start_at"


class RevisionSessionRepository(SqlRepository):
    """Bảng session_revisions + session_revision_questions (log phiên ôn tập)."""

    def chapter_exists(self, chapter_id: int) -> bool:
        return bool(self._rows("SELECT 1 FROM chapters WHERE chapter_id=:id", id=chapter_id))

    def create(self, user_id: int, chapter_id: int) -> int:
        return self.db.execute(
            text(
                "INSERT INTO session_revisions (user_id, chapter_id) VALUES (:user, :chapter) "
                "RETURNING session_id"
            ),
            {"user": user_id, "chapter": chapter_id},
        ).scalar_one()

    def add_questions(self, session_id: int, question_ids: list[int]) -> None:
        """Lưu các câu theo thứ tự; bỏ qua id không có trong theory_questions."""
        self._execute(
            """
            INSERT INTO session_revision_questions (session_id, question_id, question_order)
            SELECT :session, q.question_id, x.ord
            FROM unnest(CAST(:ids AS int[])) WITH ORDINALITY AS x(question_id, ord)
            JOIN theory_questions q ON q.question_id = x.question_id
            """,
            session=session_id,
            ids=question_ids,
        )

    def owner(self, session_id: int) -> int | None:
        found = self._first(
            "SELECT user_id FROM session_revisions WHERE session_id=:id", id=session_id
        )
        return None if found is None else found["user_id"]

    def close(self, session_id: int, end_expr: str) -> None:
        """Ghi end_at lần đầu. end_expr là một trong END_FINISHED / END_ABANDONED."""
        if end_expr not in (END_FINISHED, END_ABANDONED):
            raise ValueError("end_expr không hợp lệ")
        self._execute(
            f"UPDATE session_revisions SET end_at = {end_expr} "
            "WHERE session_id=:id AND end_at IS NULL",
            id=session_id,
        )

    def delete(self, session_id: int) -> None:
        self._execute("DELETE FROM session_revisions WHERE session_id=:id", id=session_id)

    _FILTERS = f"""
        FROM session_revisions s
        JOIN users u ON u.user_id = s.user_id
        LEFT JOIN students st ON st.student_id = s.user_id
        JOIN chapters c ON c.chapter_id = s.chapter_id
        LEFT JOIN lectures l ON l.lecturer_id = c.lecturer_id
        WHERE (CAST(:chapter AS integer) IS NULL OR s.chapter_id = :chapter)
          AND (CAST(:q AS varchar) IS NULL
               OR u.username ILIKE '%' || :q || '%' OR st.fullname ILIKE '%' || :q || '%')
          AND (CAST(:state AS varchar) IS NULL OR {STATE_SQL} = :state)
    """

    def count(self, filters: dict) -> int:
        return self._rows("SELECT count(*) AS n " + self._FILTERS, **filters)[0]["n"]

    def page(self, filters: dict, limit: int, offset: int) -> list[dict]:
        return self._rows(
            f"""
            SELECT s.session_id, s.user_id, s.chapter_id, u.username, st.fullname,
                   c.title AS chapter_title, l.title AS lecture_title,
                   s.start_at AT TIME ZONE {TZ} AS started_at,
                   s.end_at AT TIME ZONE {TZ} AS ended_at,
                   {STATE_SQL} AS state
            {self._FILTERS}
            ORDER BY s.start_at DESC NULLS LAST, s.session_id DESC
            LIMIT :limit OFFSET :offset
            """,
            **filters,
            limit=limit,
            offset=offset,
        )

    def questions_of(self, session_ids: list[int]) -> list[dict]:
        return self._rows(
            """
            SELECT sq.session_id, sq.question_id, sq.question_order, q.content
            FROM session_revision_questions sq
            JOIN theory_questions q ON q.question_id = sq.question_id
            WHERE sq.session_id = ANY(CAST(:ids AS int[]))
            ORDER BY sq.session_id, sq.question_order NULLS LAST, sq.question_id
            """,
            ids=session_ids,
        )


class AiQuotaRepository(SqlRepository):
    """Cột students.ai_quota_remaining: số lượt tạo đề AI còn lại trong ngày của sinh viên."""

    def remaining(self, student_id: int) -> int | None:
        """None nếu tài khoản chưa có hồ sơ sinh viên."""
        found = self._first(
            "SELECT ai_quota_remaining FROM students WHERE student_id = :id", id=student_id
        )
        return None if found is None else max(0, int(found["ai_quota_remaining"] or 0))

    def use_one(self, student_id: int) -> bool:
        """Trừ 1 lượt (trong transaction hiện tại). False nếu đã hết lượt."""
        return bool(
            self._rows(
                "UPDATE students SET ai_quota_remaining = ai_quota_remaining - 1 "
                "WHERE student_id = :id AND ai_quota_remaining > 0 RETURNING student_id",
                id=student_id,
            )
        )
