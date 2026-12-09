"""Exercise real PostgreSQL aggregation using temporary tables only."""

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.modules.workspace.analytics import statistics

pytestmark = pytest.mark.skipif(
    not os.getenv("WORKSPACE_ANALYTICS_TEST_URL"), reason="Needs local PostgreSQL"
)


@pytest.fixture
def analytics_db():
    engine = create_engine(os.environ["WORKSPACE_ANALYTICS_TEST_URL"])
    with engine.connect() as connection, connection.begin():
        connection.exec_driver_sql("""
          CREATE TEMP TABLE users(user_id int,username text);
          CREATE TEMP TABLE students(student_id int,fullname text);
          CREATE TEMP TABLE practice_rooms(room_id int,title text,database_id int,
            duration int,start_time timestamp,end_time timestamp,status text);
          CREATE TEMP TABLE sql_question_in_rooms(question_id int,room_id int,origin_question text);
          INSERT INTO sql_question_in_rooms VALUES (1,1,'Câu 1'),(2,1,'Câu 2');
          CREATE TEMP TABLE sql_questions(question_id int,database_id int,points numeric,
            question_order int DEFAULT 1,content text DEFAULT 'Câu',
            reference_sql text DEFAULT 'SELECT 1',
            expected_result jsonb,unlock boolean DEFAULT true,is_required boolean DEFAULT false,
            dependency_status text);
          CREATE TEMP TABLE sql_question_dependencies(question_id int,prerequisite_question_id int);
          CREATE TEMP TABLE practice_attempts(attempt_id int,room_id int,user_id int,
            database_id int,start_at timestamp,end_at timestamp,status text,violation_count int);
          CREATE TEMP TABLE submissions(submission_id int,attempt_id int,question_id int,
            submitted_at timestamp,score numeric);
          INSERT INTO users VALUES (1,'one'),(2,'two'),(3,'three'),(4,'four');
          INSERT INTO students VALUES (1,'Sinh viên Một'),(2,'Sinh viên Hai');
          INSERT INTO practice_rooms VALUES
            (1,'Thi thật',1,60,NULL,NULL,'open'),(2,'Luyện tập',1,NULL,NULL,NULL,'open');
          INSERT INTO sql_questions(question_id,database_id,points) VALUES (1,1,5),(2,1,5);
          INSERT INTO practice_attempts VALUES
            (1,1,1,1,LOCALTIMESTAMP,LOCALTIMESTAMP,'submitted',0),
            (2,1,2,1,LOCALTIMESTAMP,NULL,'in_progress',0),
            (3,1,3,1,LOCALTIMESTAMP,LOCALTIMESTAMP,'submitted',0),
            (4,2,1,1,LOCALTIMESTAMP,LOCALTIMESTAMP,'submitted',0),
            (5,2,1,1,LOCALTIMESTAMP,LOCALTIMESTAMP,'submitted',0),
            (6,1,4,1,LOCALTIMESTAMP,LOCALTIMESTAMP,'submitted',0);
          UPDATE sql_question_in_rooms f SET origin_question=
            '{"_queryx":"exam.question.v1","question":' || to_jsonb(q)::text || '}'
            FROM sql_questions q WHERE f.question_id=q.question_id;
          INSERT INTO sql_question_in_rooms
            SELECT q.question_id,2,'{"_queryx":"practice.question.v1","attempts":' ||
              jsonb_build_object('4',to_jsonb(q),'5',to_jsonb(q))::text || '}' FROM sql_questions q;
          INSERT INTO submissions VALUES
            (1,1,1,LOCALTIMESTAMP,5),
            (2,2,1,LOCALTIMESTAMP,5),(3,2,2,LOCALTIMESTAMP,5),
            (4,4,1,LOCALTIMESTAMP,5),(5,5,1,LOCALTIMESTAMP,0),
            (6,6,1,LOCALTIMESTAMP,NULL);
        """)
        with Session(bind=connection) as db:
            yield db
    engine.dispose()


def test_exam_counts_finished_graded_attempts_and_unanswered_as_zero(analytics_db):
    result = statistics(analytics_db, 1)
    assert result["summary"]["fully_graded"] == 2
    assert result["summary"]["average_score"] == 2.5
    assert result["summary"]["passed"] == 1
    assert [item["count"] for item in result["distribution"]] == [1, 0, 1, 0, 0]
    entries = {e["attemptId"]: e for e in result["entries"]}
    assert entries["1"]["score"] == 5
    assert entries["1"]["unansweredQuestions"] == 1
    assert entries["1"]["rank"] == 1
    assert entries["3"]["score"] == 0
    assert entries["3"]["gradeStatus"] == "graded"
    assert entries["3"]["rank"] == 2
    assert entries["2"]["rank"] is None
    assert not entries["2"]["completed"]
    assert entries["6"]["score"] is None
    assert entries["6"]["gradeStatus"] == "pending"


def test_practice_counts_repeated_attempts_without_exam_ranking(analytics_db):
    result = statistics(analytics_db, 2)
    assert result["summary"]["students"] == 1
    assert result["summary"]["attempts"] == 2
    assert result["summary"]["finished"] == 2
    assert result["summary"]["average_score"] is None
    assert result["summary"]["passed"] == 0
    assert all(e["rank"] is None for e in result["entries"])
    assert sum(b["count"] for b in result["distribution"]) == 0


def test_filter_preserves_room_totals_and_completed_ranking(analytics_db):
    result = statistics(analytics_db, 1, search="one", filter="graded")
    assert result["total"] == 1
    assert result["entries"][0]["rank"] == 1
    assert result["summary"]["attempts"] == 4
    assert result["summary"]["average_score"] == 2.5
    assert analytics_db.execute(text("SELECT count(*) FROM practice_attempts")).scalar() == 6


def test_audit_finished_exam_keeps_its_original_maximum(analytics_db):
    before = next(e for e in statistics(analytics_db, 1)["entries"] if e["attemptId"] == "1")
    analytics_db.execute(
        text("INSERT INTO sql_questions(question_id,database_id,points) VALUES (3,1,10)")
    )
    after = next(e for e in statistics(analytics_db, 1)["entries"] if e["attemptId"] == "1")
    assert after["maxScore"] == before["maxScore"]
    assert after["scoreOutOf10"] == before["scoreOutOf10"]
