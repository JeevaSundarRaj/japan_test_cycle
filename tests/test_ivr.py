from tests.ivr_audio_common import CAPTURE_SECONDS, NO_IVR, assert_ivr, save_reference, heard, scores, setup
from tests.test_search_and_message import _screenshot_all


def _end_calls(dialers):
    for d in dialers.values():
        d.end_call_if_active()


def _capture_from_ring(caller, callee):
    """Start recording as early as possible so the IVR's opening isn't missed, then answer."""
    try:
        caller.start_capture(timeout=2)  # early media, if the caller already has a remote track
        started = True
    except Exception:
        started = False
    callee.answer()
    if not started:
        caller.start_capture()


def test_ivr(browser, credentials, test_data):
    """The cc and dept IVRs play to a caller once answered; a cc outbound call plays no IVR."""
    cc, default_persona = test_data["cc_name"], test_data["support_default_persona"]
    pages, dialers = setup(browser, credentials, test_data, ("test_support_user", "lite_1_user"))
    support, lite_1 = dialers["test_support_user"], dialers["lite_1_user"]
    try:
        support.close_new_call_overlay()

        # 1. Lite 1 calls the test cc number; support answers; lite 1 hears the cc IVR
        lite_1.call_number(test_data["cc_number"])
        _capture_from_ring(lite_1, support)
        lite_1.page.wait_for_timeout(CAPTURE_SECONDS * 1000)
        lite_1.stop_capture()
        _end_calls(dialers)  # cut the call as soon as the IVR has played, before slow transcription
        save_reference(lite_1, "ivr_test_cc")
        assert_ivr(heard(lite_1), "test_cc")
        support.dismiss_wrap_up(timeout=2000)

        # 2. Lite 1 calls the test dept number; support answers; lite 1 hears the dept IVR
        lite_1.call_number(test_data["dept_number"])
        _capture_from_ring(lite_1, support)
        lite_1.page.wait_for_timeout(CAPTURE_SECONDS * 1000)
        lite_1.stop_capture()
        _end_calls(dialers)  # cut the call as soon as the IVR has played, before slow transcription
        save_reference(lite_1, "ivr_test_dept")
        assert_ivr(heard(lite_1), "test_dept")
        support.dismiss_wrap_up(timeout=2000)

        # 3. Support calls Lite 1 with caller ID "test cc"; lite 1 answers; no IVR for support
        support.call("Lite 1", "callResultCallBtn", caller_id=cc)
        lite_1.expect_notification(cc, timeout=30000)
        lite_1.answer()
        support.page.wait_for_timeout(1000)
        support.capture_audio(CAPTURE_SECONDS)
        text = heard(support)
        s = scores(text)
        assert max(s.values()) < NO_IVR, f"IVR detected on a cc outbound call: {s}; heard: {text!r}"
    except Exception:
        _screenshot_all(pages, "failure_ivr")
        raise
    finally:
        _end_calls(dialers)
        support.dismiss_wrap_up(timeout=8000)  # the wrap-up modal blocks the call button
        try:
            support.restore_caller_id(default_persona)
        except Exception:
            _screenshot_all(pages, "failure_ivr_restore")
            raise
