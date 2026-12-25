import { afterNextRender, Component, effect, ElementRef, inject, input, signal } from '@angular/core';
import type { Format } from './cliproom.service';

export interface Clip {
  file: Blob;
  format: Format;
  method: string;
}

@Component({
  selector: 'app-result',
  standalone: true,
  templateUrl: './result.component.html',
})
export class ResultComponent {
  // Podatke šalje roditelj preko [clip]="clip".
  clip = input.required<Clip>();
  url = signal('');
  private readonly host = inject(ElementRef<HTMLElement>);

  constructor() {
    effect(onCleanup => {
      const url = URL.createObjectURL(this.clip().file);
      this.url.set(url);
      // Oslobodi memoriju pri zamjeni datoteke ili uklanjanju komponente.
      onCleanup(() => URL.revokeObjectURL(url));
    });

    afterNextRender(() => this.host.nativeElement.scrollIntoView({ block: 'nearest' }));
  }
}
