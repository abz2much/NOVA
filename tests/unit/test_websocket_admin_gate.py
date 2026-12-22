"""Guards for the websocket admin-authorisation fix (11 Sept 2026).

Before this fix, every one of Nova's ~34 websocket commands was reachable by
any authenticated Home Assistant user, admin or not — including config
writes, lockdown, and dismissing intrusion events (flagged in an external
security review of commit eb964825). Home Assistant's own convention for
this is the `websocket_api.require_admin` decorator (see
homeassistant/components/config/core.py upstream for the reference pattern:
`@require_admin` above `@websocket_command` above `@async_response`).

These are source-level guards, same reasoning as test_conversation_dispatch.py
and test_conversation_memory_seed.py: exercising the real websocket module
needs a live HA websocket_api, which the test suite stubs out rather than
imports (see tests/conftest.py's `jc.websocket` stub), so we assert on the
source text instead.

Commands gated here mutate state or reveal security-relevant state: config
writes, lockdown, knowledge read is left open but writes are gated, intrusion
handling, camera identity, goals/suggestions, and the enable/disable toggles
on biometrics/semantic-search/energy-agency. Pure reads (get_panel_data,
get_activity_log, diagnostics, sparklines, etc.) are deliberately left open —
gating everything would lock ordinary panel use behind admin for no security
benefit.

Reaffirmed 13 Sept 2026: an external review flagged get_panel_data,
get_activity_log, search_memory, and get_person_routines specifically as
readable by any signed-in user, admin or not. This remained a deliberate
design — an accepted risk, not an oversight. Don't re-gate these without
an explicit compatibility decision; it silently breaks the panel for non-admin
household members, not just narrows what they can see.

Changed 8 Nov 2026 (8.85.7), by an explicit decision: search_memory is now
admin only, with a 200 character query and 20 result cap. It searches every
resident's chats and the panel never calls it, so nothing breaks. The rest of
that list stays open as before. camera_diagnostics is admin only too, like
camera_snapshot.
"""
from ws_sources import ws_text

# type string -> must be admin-gated
ADMIN_GATED_TYPES = [
    "security_trust",
    "security_snooze",
    "repairs_list",
    "repairs_approve",
    "repairs_ignore",
    "updates_list",
    "updates_install",
    "updates_restart",
    "reload_appliances",
    "set_lockdown",
    "add_knowledge",
    "forget_knowledge",
    "forget_person_routine",
    "update_config",
    "run_analysis",
    "suggestion_action",
    "suggestion_yaml",
    "rename_camera",
    "biometrics",
    "energy",
    "mode",
    "intrusion",
    "voice_confirm_test",
    "semantic_search",
    "documents",
    "camera_location",
    "goal_action",
    "pending_fact_action",
    "edit_pending_fact",
    "list_decisions",
    "get_decision",
    "set_decision_outcome",
    "get_setup_health",
    "list_automation_inventory",
    "list_automation_trials",
    "automation_trial_feedback",
    "get_provider_activity",
    "get_spoken_history",
    "repeat_spoken",
    "list_models",
    "test_provider_endpoint",
    "apply_ai_config",
    "get_credential_status",
    "set_credential",
    "delete_credential",
    # Added when the list was found to cover 36 of the 41 gated commands.
    "camera_snapshot",
    "clear_scene_memory",
    "get_debug_log",
    "list_actions",
    "say_hello",
    # Faces tab: the list shows who was seen on which camera, add and remove
    # change who the opt in intrusion stand down trusts.
    "list_faces",
    "add_resident",
    "remove_resident",
    # Relations (8.7.13): confirming, rejecting, removing and editing the
    # links Nova may use. nova/list_relations is a read, open like get_knowledge.
    "relation_action",
    "edit_relation",
    # Voice phrases (8.32.0): every command, the reads too. An entry names
    # what Nova will run, and the test box shows which phrases exist.
    "voice_phrases_list",
    "voice_phrases_save",
    "voice_phrases_delete",
    "voice_phrases_set_enabled",
    "voice_phrases_test",
    # Nova Voice ID (8.36.0): every command. They read and delete people's
    # voice data in the app, start a recording, or show the app's token.
    "voice_id_profiles",
    "voice_id_record",
    "voice_id_record_cancel",
    "voice_id_record_status",
    "voice_id_delete",
    "voice_id_token_get",
    "voice_id_token_set",
    # The convenience path (8.48.0): the comparison shows what Nova noticed
    # about the household, and a choice changes what Nova tells it.
    "convenience_status",
    "convenience_choice",
    # Fixed in 8.85.7. search_memory reads every
    # resident's chats and the panel never calls it. camera_diagnostics can
    # wake a camera's stream; the sibling camera_snapshot was already gated.
    "search_memory",
    "camera_diagnostics",
]


def test_sensitive_commands_require_admin():
    src = ws_text()
    missing = []
    for t in ADMIN_GATED_TYPES:
        anchor = f'vol.Required("type"): "nova/{t}",'
        idx = src.find(anchor)
        assert idx != -1, f"couldn't find registration for nova/{t} — has it been renamed?"
        # the decorator stack sits on the lines immediately above the anchor
        preceding = src[max(0, idx - 200):idx]
        if "@websocket_api.require_admin" not in preceding:
            missing.append(t)
    assert not missing, f"these sensitive commands are missing @websocket_api.require_admin: {missing}"


def test_require_admin_used_at_least_once_per_gated_command():
    src = ws_text()
    # Exactly one decorator per listed command: a new admin gated command that
    # is not added to ADMIN_GATED_TYPES (or a listed one that lost its gate)
    # changes the count and fails here.
    assert src.count("@websocket_api.require_admin") == len(ADMIN_GATED_TYPES) == 71


def test_require_admin_sits_above_websocket_command_not_below():
    # Matches the upstream HA pattern: require_admin, then websocket_command,
    # then async_response — require_admin must be OUTERMOST (topmost), or it
    # silently never runs, since Python decorators apply bottom-up.
    src = ws_text()
    assert "@websocket_api.require_admin\n@websocket_api.websocket_command({" in src
    # For every require_admin occurrence, the very next line must be
    # websocket_command (not async_response, not the def).
    lines = src.split("\n")
    for i, line in enumerate(lines):
        if line.strip() == "@websocket_api.require_admin":
            nxt = lines[i + 1].strip()
            assert nxt.startswith("@websocket_api.websocket_command("), (
                f"require_admin at line {i+1} is not immediately followed by "
                f"websocket_command — decorator order is wrong, admin check "
                f"will never run"
            )
