import type {
  CategoryKey,
  CurationDistrict,
  DistrictKey,
  Proposal,
  ProposalResolution,
} from '../../api/types';
import { ApiError } from '../../api/client';

export function isDistrictKey(k: DistrictKey | CategoryKey): k is DistrictKey {
  return 'raw_string' in k;
}

export function keyText(k: DistrictKey | CategoryKey): string {
  return isDistrictKey(k)
    ? `"${k.raw_string}" / ${k.source ?? 'any source'} / ${k.province_context ?? 'no province'}`
    : `"${k.reported_label}" (normalized label, all sources)`;
}

export function describeResolution(r: ProposalResolution, districts?: CurationDistrict[]): string {
  if ('pcode' in r) {
    const d = districts?.find((x) => x.pcode === r.pcode);
    return d ? `${r.pcode} ${d.name}` : r.pcode;
  }
  if ('exclude' in r) return 'not a district (exclude)';
  if ('canonical_category' in r) return r.canonical_category;
  return 'out of scope';
}

export function describePrevious(p: Proposal, districts?: CurationDistrict[]): string {
  const prev = p.previous;
  if (!prev) return 'no previous mapping';
  if ('matched_pcode' in prev) {
    if (!prev.matched_pcode) return 'unresolved';
    const d = districts?.find((x) => x.pcode === prev.matched_pcode);
    return `${prev.matched_pcode}${d ? ` ${d.name}` : ''}${prev.match_method ? ` [${prev.match_method}]` : ''}`;
  }
  return prev.canonical_category ?? 'unmapped';
}

export function formatWhen(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.toISOString().slice(0, 16).replace('T', ' ')} UTC`;
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return `${e.status}: ${e.detail ?? e.message}`;
  return e instanceof Error ? e.message : 'Request failed';
}
