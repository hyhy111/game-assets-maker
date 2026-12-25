import { seedanceTaskPhase } from '@/seedance-ui';
import type { SeedanceTask, SourceMedia } from '@/types';

export interface ProjectVideo {
  key: string;
  id: string;
  via: 'task' | 'media';
  source: 'generated' | 'imported';
  date: string;
  url: string;
  poster: string;
  duration?: number | null;
  resolution?: string;
  fps?: number;
}

export function collectProjectVideos(tasks: SeedanceTask[], media: SourceMedia[]): ProjectVideo[] {
  const videos = new Map<string, ProjectVideo>();
  for (const item of media) {
    if (item.kind !== 'video' || !item.url) continue;
    const key = item.generated_id ? `task:${item.generated_id}` : `media:${item.id}`;
    videos.set(key, {
      key, id: item.id, via: 'media', source: item.generated_id ? 'generated' : 'imported',
      date: item.imported_at, url: item.url, poster: item.thumbnail_url,
      duration: item.duration,
      resolution: item.width && item.height ? `${item.width} × ${item.height}` : undefined,
    });
  }
  // Prefer the account's task over a shared download so creation retains the task link.
  for (const task of tasks) {
    if (seedanceTaskPhase(task) !== 'succeeded' || !task.output_urls.video) continue;
    const key = `task:${task.local_id}`;
    const output = task.remote.output;
    const fps = Number(output?.fps ?? task.remote.fps);
    const duration = Number(output?.duration ?? task.remote.duration);
    videos.set(key, {
      key, id: task.local_id, via: 'task', source: 'generated',
      date: task.created_at, url: task.output_urls.video,
      poster: task.output_urls.thumbnail || task.input_urls.first_frame,
      duration: duration > 0 ? duration : task.request.duration,
      resolution: String(output?.resolution || task.remote.resolution || task.request.resolution || ''),
      fps: fps > 0 ? fps : undefined,
    });
  }
  return [...videos.values()].sort((a, b) => Date.parse(b.date) - Date.parse(a.date) || a.key.localeCompare(b.key));
}
