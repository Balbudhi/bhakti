"""Project explicitly adjudicated choices into the existing local catalog.

This boundary validates custody and projection, not linguistic truth. Callers
select useful semantic decisions after reviewing the candidate and whole packet;
bookkeeping decisions need not become reusable catalog entries.
"""
from __future__ import annotations

import copy
import hashlib
import re

import bhakti_translation_catalog as catalog
import bhakti_translation_policy as policy


def catalog_rules() -> dict:
    """Canonical editorial identity shared with compact/subscription retrieval.

    The shorter model prompt is separately frozen by the application manifest;
    its length or transport wording cannot stale otherwise identical decisions.
    """
    return {'contextual-translation': hashlib.sha256(policy.editorial_contract().encode()).hexdigest()}


def _selected_english(line, indices):
    selected, covered, parts = set(indices), set(), []
    interrupted = False
    start, end = None, None
    for match in re.finditer(r'\{(\d+(?:,\d+)*):([^{}]*)\}', line['english']):
        group = {int(value) for value in match[1].split(',')}
        if not group & selected:
            interrupted = interrupted or bool(parts)
            continue
        if interrupted:
            raise ValueError('Catalog choice has discontiguous English; review a complete unit instead')
        if not group <= selected:
            raise ValueError('Catalog choice does not cover the shared English group')
        covered.update(group)
        parts.append(match[2])
        start = match.start() if start is None else start
        end = match.end()
    if covered != selected or not ''.join(parts).strip():
        raise ValueError('Catalog choice has no complete linked English realization')
    # Each contiguous displayed group is collected once, in English order.
    # Never multiply a group by its source-index count or hide intervening words.
    span = line['english'][start:end]
    return re.sub(r'\{\d+(?:,\d+)*:([^{}]*)\}', r'\1', span).strip()


def build_proposals(exported: dict, selected: list[int]) -> list[dict]:
    """Read-only preflight: exact exported decisions -> native unreviewed proposals.

    No shared catalog writes. Empty external evidence is valid for a contextual
    inference; a cited witness must exist, match its bytes and support its claimed
    kind. The adjudicator explicitly selects a subset, including the empty set.
    """
    rows = exported['sense_decisions']
    if not isinstance(rows, list) or catalog._digest(rows) != exported['sense_decisions_sha256']:
        raise ValueError('Exported sense decisions changed')
    if (not isinstance(selected, list) or any(type(i) is not int or not 0 <= i < len(rows) for i in selected)
            or selected != sorted(set(selected))):
        raise ValueError('Catalog decision selection must be sorted unique valid indices')
    evidence = exported['sense_decision_evidence']
    if not isinstance(evidence, list) or any(not isinstance(item, dict) for item in evidence):
        raise ValueError('Invalid exported decision evidence')
    by_id = {item.get('id'): item for item in evidence}
    if len(by_id) != len(evidence):
        raise ValueError('Duplicate exported decision evidence')
    bases = {'contextual-inference': 'contextual_inference',
             'dictionary-supported': 'dictionary_supported',
             'traditional-interpretation': 'traditional_interpretation'}
    proposals = []
    for index in selected:
        row = rows[index]
        if row.get('evidence_kind') not in bases:
            raise ValueError('Unresolved or unsupported catalog evidence basis')
        query = catalog.reader_query(exported['slug'], exported['candidate'], row['line_id'],
                                     row['word_indices'], rules=catalog_rules())
        if query is None:
            raise ValueError('Unknown language or incomplete source for catalog choice')
        line = exported['candidate']['SONG_LINES'][row['line_id']]
        refs = row['evidence_ids']
        if (not isinstance(refs, list) or any(not isinstance(ref, str) or ref not in by_id for ref in refs)
                or len(set(refs)) != len(refs)):
            raise ValueError('Catalog choice references missing or duplicate evidence')
        rendering = row.get('rendering')
        if not isinstance(rendering, dict):
            raise ValueError('Catalog choice requires a reviewed rendering decision')
        if (rendering.get('mode') == 'form' or (rendering.get('mode') == 'retain' and row['unit_kind'] != 'name')):
            if not rendering.get('candidates_checked'):
                raise ValueError('Formation or non-name retention requires a consequential English comparison')
        proposal = {'query': query, 'unit_kind': row['unit_kind'],
                    'meaning': row['chosen_meaning'],
                    'popup': '; '.join(line['words'][i]['gloss'] for i in row['word_indices']),
                    'english': _selected_english(line, row['word_indices']),
                    'basis': bases[row['evidence_kind']], 'reason': row['contextual_reason'],
                    'rule_ids': ['contextual-translation'],
                    'evidence': [copy.deepcopy(by_id[ref]) for ref in refs],
                    'rendering': copy.deepcopy(rendering)}
        catalog._validate_proposal(proposal)
        errors = catalog._evidence_errors(proposal)
        if errors:
            raise ValueError('; '.join(errors))
        proposals.append(proposal)
    return proposals


def promote(root, proposals: list[dict], adjudication: dict) -> list[str]:
    """Idempotent native catalog writes, only after the reader is adopted.

    The application journal owns retry and status. Exceptions may leave a prefix
    promoted, which native content-addressed propose/review safely reuses.
    """
    destination = catalog.catalog_root(root)
    ids = []
    for proposal in proposals:
        record = catalog.propose(destination, proposal)
        reviewed = catalog.review(destination, record['id'], reviewer=adjudication['reviewer'],
                                  reason=adjudication['reason'])
        ids.append(reviewed['id'])
    return ids
