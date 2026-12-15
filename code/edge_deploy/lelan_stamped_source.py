"""Pure producer of a bounded, observation-stamped intent for the separate guard.

This component neither arms the guard nor publishes a command. Its inputs are supplied
by trusted local capture, inference and independent target/authority consumers.
"""
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2]
SHADOW = runpy.run_path(str(ROOT / 'PROJECT_RECOVERY/experiments/EXP_SHADOW_014/evaluate.py'))
REPLAY = SHADOW['GATE']
CONTEXT_VETOES = {'target_unverified', 'drive_source_authority_unverified', 'emergency_stop_state_unknown'}


def bind_intent(bundle, *, now_monotonic_ns, target=None, authority=None, expected_mode='capture-approved'):
    """Return a candidate or explicit vetoes, evaluated at the caller's actual monotonic time.

    For file replay pass its recorded decision instant. For a live caller sample the
    current clock. The supplied clock bridge must still cover this handoff. A caller
    that queues a returned candidate must preserve its stamp through all intermediaries.
    """
    result = dict(intent=None, vetoes=[], source_ros_bounds_ns=None, source_age_at_handoff_ns=None,
                  evaluated_monotonic_ns=now_monotonic_ns, publications=0)
    veto = result['vetoes']
    try:
        shadow = SHADOW['evaluate'](**bundle)
        camera = bundle['camera']
        mode = camera.get('mode')
        report_now = bundle['decision_monotonic_ns']
        if (type(now_monotonic_ns) is not int or now_monotonic_ns < report_now
                or expected_mode not in ('capture-approved', 'fixture') or mode != expected_mode):
            veto.append('wrong_mode_or_regressed_handoff_clock')
            return result
        veto.extend(k for k in shadow['vetoes'] if k not in CONTEXT_VETOES)
        limits = REPLAY['Limits'](**shadow['thresholds'])
        age_limit = int(limits.max_age_s * SHADOW['NS'])
        uncertainty = shadow['clock_bridge']
        source = shadow['camera_event']['source_monotonic_ns']
        clock_ok = uncertainty and uncertainty['usable'] and source is not None
        if not clock_ok or not 0 <= now_monotonic_ns - uncertainty['last_sample_mono_ns'] <= age_limit:
            veto.append('clock_bridge_unavailable_or_expired_at_handoff')
        else:
            # Stamp with the earliest plausible source time. This cannot move a pre-arm
            # observation across a later arm boundary by choosing a favorable offset.
            q = SHADOW['CAMERA_TICK_NS']
            earliest = source + uncertainty['offset_min_ns'] - q
            latest = source + uncertainty['offset_max_ns'] + q
            ros_now_upper = now_monotonic_ns + uncertainty['offset_max_ns']
            result['source_ros_bounds_ns'] = [earliest, latest]
            result['source_age_at_handoff_ns'] = now_monotonic_ns - source
            if earliest <= 0 or latest > now_monotonic_ns + uncertainty['offset_min_ns'] or ros_now_upper - earliest > age_limit:
                veto.append('observation_expired_or_future_at_handoff')
        # The independent witness must refer to the exact image. The age of this
        # observation has already been checked above using its original camera stamp.
        target = target if isinstance(target, dict) else {}
        authority = authority if isinstance(authority, dict) else {}
        target_bound = (target.get('rgb_sha256') == camera.get('rgb8_sha256') and
                        SHADOW['digest'](target.get('rgb_sha256')))
        candidates = target.get('candidates') if target_bound else None
        target_status = REPLAY['select_target'](bundle['inference']['prompt'], candidates)
        if target_status != 'target_unique':
            veto.append(target_status)
        status_time = authority.get('checked_monotonic_ns')
        if type(status_time) is not int or not 0 <= now_monotonic_ns - status_time <= age_limit:
            veto.append('authority_snapshot_missing_stale_or_future')
        if authority.get('exclusive_source') is not True:
            veto.append('drive_source_authority_unverified')
        if authority.get('emergency_stop') is not False:
            veto.append('emergency_stop_active_or_unknown')
        if veto:
            return result
        index = shadow['nearest_source_pair']['row_index']
        selected = bundle['scan']['rows'][index]
        # Reapply the same reference governor at handoff with worst-case ages and
        # the witnessed state. Nav2 and the independent final guard remain downstream.
        governed = REPLAY['ReplayGate'](limits).evaluate(now_ns=ros_now_upper, camera_ns=earliest,
                    policy_ns=earliest, scan=selected, prompt=bundle['inference']['prompt'],
                    candidates=candidates, actions=bundle['inference']['actions'],
                    exclusive_source=authority['exclusive_source'], emergency_stop=authority['emergency_stop'])
        result['governor'] = governed
        if governed['decision'] not in ('pass', 'restricted'):
            veto.append(governed['reason'])
            return result
        result['intent'] = dict(frame_id='base_link', stamp_ns=earliest, original_v4l2_monotonic_ns=source,
                input_rgb_sha256=camera['rgb8_sha256'], components=[governed['evaluated_m_s'],0.,0.,0.,0.,governed['evaluated_rad_s']])
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError) as exc:
        veto.append('malformed_bundle_or_evidence')
        result['error_type'] = type(exc).__name__
    return result
