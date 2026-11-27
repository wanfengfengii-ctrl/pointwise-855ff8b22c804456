import json

from festival_http import Problem, database, encode, number
from proofs.compare import compare_proofs
from proofs.paginate import paginate_revision
from texts.revisions import get_revision


def initialize_proofs(path):
    with database(path, write=True) as connection:
        connection.execute('''
            CREATE TABLE IF NOT EXISTS proofs (
                proof_id INTEGER PRIMARY KEY,
                payload TEXT NOT NULL
            )
        ''')


def create_proof(path, revisions, revision_id, base_proof_id=None):
    revision = get_revision(revisions, revision_id)
    base = None
    if base_proof_id not in (None, ''):
        base = get_proof(path, base_proof_id)
    proof = {
        'revision_id': revision['revision_id'],
        'manuscript': revision['manuscript'],
        'pages': paginate_revision(revision),
    }
    if base is not None:
        proof['comparison'] = {
            'base_proof_id': base['proof_id'], 'changes': compare_proofs(base, proof),
        }
    with database(path, write=True) as connection:
        cursor = connection.execute('INSERT INTO proofs (payload) VALUES (?)', (encode(proof),))
        proof['proof_id'] = cursor.lastrowid
    return proof


def get_proof(path, proof_id):
    proof_id = number(proof_id, '校样号')
    with database(path) as connection:
        record = connection.execute(
            'SELECT payload FROM proofs WHERE proof_id = ?', (proof_id,),
        ).fetchone()
    if record is None:
        raise Problem(404, f'没有校样 {proof_id}')
    proof = json.loads(record['payload'])
    proof['proof_id'] = proof_id
    return proof
