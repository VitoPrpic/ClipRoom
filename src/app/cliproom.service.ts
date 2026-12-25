import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';

export type Format = 'mp4' | 'mp3';

export interface Tools {
  ffmpeg: boolean;
  downloader: boolean;
  deno: boolean;
}

@Injectable({ providedIn: 'root' })
export class CliproomService {
  private readonly http = inject(HttpClient);

  status() {
    return this.http.get<Tools>('/api/status');
  }

  // Umjesto fetch() iz app.js. HttpClient dodaje parametre na URL.
  convert(url: string, format: Format, quality: string) {
    return this.http.post('/api/convert', url, {
      params: { source: 'youtube', format, quality },
      headers: { 'X-Cliproom': '1' },
      responseType: 'blob', // MP4 ili MP3
      observe: 'response',  // uz tijelo čitamo i zaglavlje X-Processing
    });
  }
}

// Uz responseType 'blob' i JSON s porukom o grešci može stići kao Blob.
export async function errorMessage(error: unknown): Promise<string> {
  const fallback = 'Check that the Python server is running and try again.';
  if (!(error instanceof HttpErrorResponse)) return fallback;

  try {
    const data = error.error instanceof Blob
      ? JSON.parse(await error.error.text())
      : error.error;
    if (typeof data?.error === 'string') return data.error;
  } catch {
    // Ako je poslužitelj vratio HTML ili prazan odgovor, prikaži opću poruku.
  }
  return error.status ? 'HTTP ' + error.status + '. ' + fallback : fallback;
}
