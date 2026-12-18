"""Real query endpoint regressions for the terms used by the bank and paper views."""
from mathbank.database import Question


def test_cross_field_quick_search(client, db_session):
    rows = [Question(content="电压 −2.50 mV ![图](/static/uploads/hidden.png)", source="实验", review="5%_"),
            Question(content="电压 −2.50 MV #1", source="实验")]
    db_session.add_all(rows)
    db_session.commit()

    def hits(query):
        response = client.get("/api/questions", params={"q":query, "page":1})
        assert response.status_code == 200
        return [row["id"] for row in response.json()["items"]]

    assert hits("实验　mV  电压 实验") == [rows[0].id]
    assert hits("电压 MV") == [rows[1].id]
    assert hits("实验 5%_") == [rows[0].id]
    assert hits("电压 hidden") == []
    assert hits("#1") == [rows[0].id]
    assert hits("#" + "9" * 100) == []


def test_quick_search_long_input_requires_last_word(client, db_session):
    words = [f"词{i:03d}" for i in range(180)]
    row = Question(content=" ".join(words[:-1]), answer_markdown=words[-1])
    db_session.add(row)
    db_session.commit()
    for tail, expected in (([], 1), (["缺失"], 0)):
        result = client.get("/api/questions", params={"search":" ".join(words + tail), "page":1})
        assert result.status_code == 200
        assert result.json()["total"] == expected
