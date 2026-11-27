from shifts.evidence import verify_screen_evidence
from shifts.screen_client import (
    ScreenEvidenceUnavailable, fetch_screen_receipts, read_screen_sequence,
)


def collect_shift_evidence(archive, clients, shift):
    cutoffs = {}
    failures = {}
    for screen in shift['screens']:
        if screen in shift['cutoffs']:
            continue
        try:
            through = read_screen_sequence(clients, screen)
            if through < shift['starts'][screen]:
                raise ScreenEvidenceUnavailable(screen, '收场序号早于已登记开场')
            cutoffs[screen] = through
        except ScreenEvidenceUnavailable as exc:
            failures[screen] = exc
    # Store any newly observed bound before fetching receipts. Concurrent collection
    # may already have registered a bound, so use the archive's winning values.
    shift = archive.record_cutoffs(shift['shift_id'], cutoffs)
    if shift['handover'] is not None:
        return shift['handover']['screens']
    material = []
    for screen in shift['screens']:
        if screen not in shift['cutoffs']:
            raise failures.get(screen, ScreenEvidenceUnavailable(screen, '缺少收场上界'))
        after, through = shift['starts'][screen], shift['cutoffs'][screen]
        receipts = fetch_screen_receipts(clients, screen, after, through)
        try:
            material.append(verify_screen_evidence(screen, after, through, receipts))
        except ValueError as exc:
            raise ScreenEvidenceUnavailable(screen, str(exc)) from exc
    return material
