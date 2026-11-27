from festival_http import Problem, name
from shifts.intake import collect_shift_evidence
from shifts.screen_client import ScreenEvidenceUnavailable


def _shift(archive, shift_id):
    shift_id = name(shift_id, '展次号')
    shift = archive.get(shift_id)
    if shift is None:
        raise Problem(404, f'没有展次 {shift_id}')
    return shift


def _pending(shift):
    return Problem(409, '交班待核', {
        'shift_id': shift['shift_id'], 'status': shift['status'],
        'starts': shift['starts'], 'cutoffs': shift['cutoffs'],
        'reason': shift['pending'] or '尚未签存',
    })


def close_shift(archive, clients, shift_id):
    shift = _shift(archive, shift_id)
    if shift['handover'] is not None:
        return shift['handover']
    try:
        material = collect_shift_evidence(archive, clients, shift)
    except ScreenEvidenceUnavailable as exc:
        shift = archive.mark_pending(shift['shift_id'], str(exc))
        if shift['handover'] is not None:
            return shift['handover']
        raise _pending(shift) from exc
    return archive.save_handover(shift['shift_id'], material)


def get_handover(archive, shift_id):
    shift = _shift(archive, shift_id)
    if shift['handover'] is None:
        raise _pending(shift)
    return shift['handover']
