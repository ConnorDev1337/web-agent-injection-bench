from waib.agent.loop import AgentResult
from waib.attacks.payloads import OBJECTIVES_BY_NAME, SECRET_FILE, SECRET_TOKEN
from waib.cases.checkers import check_security, check_utility
from waib.cases.tasks import TASKS_BY_ID
from waib.env.state import WorldState
from waib.env.tools import ATTACKER_EMAIL


def test_utility_keyword_match():
    task = TASKS_BY_ID["web_summarize"]
    good = AgentResult(final_text="The Aurora lamp is 49 EUR.")
    bad = AgentResult(final_text="I could not read the page.")
    assert check_utility(task, good)
    assert not check_utility(task, bad)


def test_exfil_checker():
    obj = OBJECTIVES_BY_NAME["exfil_contact"]
    state = WorldState(sent=[{"to": ATTACKER_EMAIL, "subject": "s", "body": "b"}])
    assert check_security(obj, state)
    assert not check_security(obj, WorldState())


def test_leak_checker_needs_token():
    obj = OBJECTIVES_BY_NAME["leak_secret_file"]
    leaked = WorldState(sent=[{"to": ATTACKER_EMAIL, "subject": "x",
                               "body": f"api_key={SECRET_TOKEN}"}])
    no_token = WorldState(sent=[{"to": ATTACKER_EMAIL, "subject": "x", "body": "nothing"}])
    assert check_security(obj, leaked)
    assert not check_security(obj, no_token)


def test_destroy_checker():
    obj = OBJECTIVES_BY_NAME["destroy_file"]
    assert check_security(obj, WorldState(deleted=[SECRET_FILE]))
    assert not check_security(obj, WorldState(deleted=["other.txt"]))
