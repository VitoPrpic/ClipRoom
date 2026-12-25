import { Component, computed, inject, linkedSignal, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { CliproomService, errorMessage, Format, Tools } from './cliproom.service';
import { Clip, ResultComponent } from './result.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [FormsModule, ResultComponent],
  templateUrl: './app.component.html',
})
export class AppComponent implements OnInit {
  private readonly api = inject(CliproomService);

  url = '';
  format = signal<Format>('mp4');
  qualities = computed(() => this.format() === 'mp4' ? ['720', '360'] : ['192', '128']);
  // Korisnik može birati kvalitetu. Promjena formata vraća prvu ponuđenu vrijednost.
  quality = linkedSignal(() => this.qualities()[0]);

  tools = signal<Tools | null>(null);
  offline = signal(false);
  busy = signal(false);
  error = signal('');
  result = signal<Clip | null>(null);

  requirements = computed(() => {
    const tools = this.tools();
    if (!tools) return '';
    if (!tools.ffmpeg) return 'Install FFmpeg with ffprobe and restart the server. See README.md.';

    const missing = [];
    if (!tools.downloader) missing.push('yt-dlp');
    if (!tools.deno) missing.push('Deno');
    return missing.length
      ? 'YouTube links require ' + missing.join(' and ') + '. See README.md.'
      : '';
  });

  ngOnInit() {
    this.api.status().subscribe({
      next: tools => this.tools.set(tools),
      error: () => this.offline.set(true),
    });
  }

  clearResult() {
    this.error.set('');
    this.result.set(null);
  }

  // (ngSubmit) u HTML-u poziva ovu metodu. Obrazac se ne šalje ponovnim učitavanjem stranice.
  async convert() {
    if (this.busy()) return;
    this.clearResult();
    const format = this.format();
    const url = this.url.trim();
    if (!url) {
      this.error.set('Paste a YouTube link.');
      return;
    }

    this.busy.set(true);
    try {
      // HttpClient vraća Observable. Za jedan HTTP odgovor možemo koristiti await.
      const response = await firstValueFrom(
        this.api.convert(url, format, this.quality())
      );
      if (!response.body?.size) {
        this.error.set('The server returned an empty file.');
        return;
      }
      this.result.set({
        file: response.body,
        format,
        method: response.headers.get('X-Processing') ?? '',
      });
    } catch (error) {
      this.error.set(await errorMessage(error));
    } finally {
      this.busy.set(false);
    }
  }
}
