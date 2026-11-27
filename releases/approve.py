from festival_http import Problem
from proofs.workbench import get_proof
from releases.bundles import build_bundle


def approve_release(path, archive, proof_id):
    proof = get_proof(path, proof_id)
    missing = [
        {'page': page['number'], 'lines': page['missing']}
        for page in proof['pages'] if page['missing']
    ]
    if missing:
        raise Problem(409, '所审校样仍有缺译', {'proof_id': proof['proof_id'], 'missing': missing})
    return archive.append(lambda release_id: build_bundle(proof, release_id))
