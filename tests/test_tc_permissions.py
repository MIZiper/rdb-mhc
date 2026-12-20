from __future__ import annotations

import pytest
from fastapi import HTTPException

from tc.auth.permissions import (
    ROLE_EDIT_ANY,
    ROLE_READ_ALL,
    ROLE_REVIEW,
    allowed_status_transition,
    can_edit_node,
    can_see_node,
    check_edit_node,
    check_status_edit_allowed,
    check_status_transition,
)


def test_visibility_rules() -> None:
    assert can_see_node([], "public", "alice", "bob")
    assert not can_see_node([], "internal", "alice", "bob")
    assert can_see_node([], "internal", "alice", "alice")
    assert can_see_node([ROLE_READ_ALL], "confidential", "alice", "bob")
    assert can_see_node(
        ["nodes:visibility:project-a"], "project-a", "alice", "bob"
    )
    assert not can_see_node(
        ["nodes:visibility:project-b"], "project-a", "alice", "bob"
    )


def test_edit_rules() -> None:
    assert can_edit_node([], "alice", "alice")
    assert not can_edit_node([], "alice", "bob")
    assert can_edit_node([ROLE_EDIT_ANY], "alice", "bob")
    with pytest.raises(HTTPException) as exc:
        check_edit_node({"sub": "bob", "roles": []}, "alice")
    assert exc.value.status_code == 403


def test_draft_only_edit_unless_edit_any() -> None:
    check_status_edit_allowed({"sub": "alice", "roles": []}, "draft")
    with pytest.raises(HTTPException) as exc:
        check_status_edit_allowed({"sub": "alice", "roles": []}, "pending_review")
    assert exc.value.status_code == 409
    check_status_edit_allowed(
        {"sub": "bob", "roles": [ROLE_EDIT_ANY]}, "published"
    )


def test_status_transition_matrix() -> None:
    creator = {"sub": "alice", "roles": []}
    reviewer = {"sub": "bob", "roles": [ROLE_REVIEW]}
    both = {"sub": "alice", "roles": [ROLE_REVIEW]}

    assert allowed_status_transition([], "alice", "alice", "draft", "pending_review")
    assert not allowed_status_transition([], "alice", "alice", "draft", "published")
    assert not allowed_status_transition([], "alice", "bob", "draft", "pending_review")

    assert allowed_status_transition([ROLE_REVIEW], "alice", "bob", "pending_review", "draft")
    assert allowed_status_transition([ROLE_REVIEW], "alice", "bob", "pending_review", "published")
    assert allowed_status_transition([ROLE_REVIEW], "alice", "bob", "pending_review", "archived")
    assert not allowed_status_transition(
        [ROLE_REVIEW], "alice", "bob", "pending_review", "pending_review"
    )
    assert not allowed_status_transition(
        [ROLE_REVIEW], "alice", "bob", "published", "draft"
    )
    assert not allowed_status_transition(
        [ROLE_REVIEW], "alice", "bob", "draft", "published"
    )
    # Reviewers still cannot skip the review step on their own drafts.
    assert allowed_status_transition([ROLE_REVIEW], "alice", "alice", "draft", "pending_review")
    assert not allowed_status_transition(
        [ROLE_REVIEW], "alice", "alice", "draft", "published"
    )

    check_status_transition(creator, "alice", "draft", "pending_review")
    check_status_transition(reviewer, "alice", "pending_review", "published")
    check_status_transition(both, "bob", "pending_review", "archived")

    with pytest.raises(HTTPException) as exc:
        check_status_transition(creator, "alice", "published", "draft")
    assert exc.value.status_code == 403
