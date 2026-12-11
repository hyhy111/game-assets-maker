import type { BatchTrimResult } from '@/types';

type Translate = (key: string, values?: Record<string, string | number>) => string;

export function formatTrimResultMessage(
  result: BatchTrimResult,
  t: Translate,
  mode: 'global' | 'individual' = 'global',
): string {
  if (result.successCount === undefined) return result.message;

  const success = result.successCount;
  const failed = result.failedCount ?? 0;
  const values = { success, failed, total: success + failed, count: success };
  const key = failed > 0 ? 'partial' : mode === 'individual' && !result.globalCropBox ? 'individual' : 'frames';
  const parts = [t(`projectManager.trimResult.${key}`, values)];
  if ((result.audioClipCount ?? 0) > 0) {
    parts.push(t('projectManager.trimResult.audioExported', { count: result.audioClipCount! }));
  }
  if ((result.audioErrors?.length ?? 0) > 0) {
    parts.push(t('projectManager.trimResult.audioFailed', { count: result.audioErrors!.length }));
  }
  return parts.join(' · ');
}
