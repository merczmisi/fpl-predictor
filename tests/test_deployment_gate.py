from fpl_draft.deployment_gate import REQUIRED_CHECKS, deployment_allowed


def passing_conclusions():
    return {name: "success" for name in REQUIRED_CHECKS}


def test_deployment_allowed_only_when_every_check_passes():
    assert deployment_allowed(passing_conclusions())


def test_deployment_blocked_when_required_check_fails():
    conclusions = passing_conclusions()
    conclusions["frontend build"] = "failure"
    assert not deployment_allowed(conclusions)


def test_deployment_blocked_when_required_check_is_cancelled():
    conclusions = passing_conclusions()
    conclusions["backend tests"] = "cancelled"
    assert not deployment_allowed(conclusions)


def test_deployment_blocked_when_required_check_is_skipped():
    conclusions = passing_conclusions()
    conclusions["frontend tests"] = "skipped"
    assert not deployment_allowed(conclusions)


def test_deployment_blocked_when_required_check_is_missing():
    conclusions = passing_conclusions()
    conclusions.pop("backend tests")
    assert not deployment_allowed(conclusions)
