import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { NotificationService } from './notification.service';

describe('NotificationService', () => {
  let service: NotificationService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    service = TestBed.inject(NotificationService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('envía filtros paginados al consultar el historial', () => {
    service.listar({ pagina: 2, estado: 'no_leidas', tipo: 'stock_bajo', q: 'globo' }).subscribe();
    const request = http.expectOne((req) => req.url === '/api/notifications/');
    expect(request.request.params.get('pagina')).toBe('2');
    expect(request.request.params.get('estado')).toBe('no_leidas');
    expect(request.request.params.get('tipo')).toBe('stock_bajo');
    expect(request.request.params.get('q')).toBe('globo');
    request.flush({ resultados: [], paginacion: { pagina: 2, tamano_pagina: 15, total: 0, total_paginas: 1 } });
  });

  it('consulta el contador y permite lectura individual y masiva', () => {
    service.contador().subscribe((respuesta) => expect(respuesta.no_leidas).toBe(2));
    http.expectOne('/api/notifications/contador/').flush({ no_leidas: 2 });

    service.marcarLeida(7).subscribe();
    const individual = http.expectOne('/api/notifications/7/leer/');
    expect(individual.request.method).toBe('PATCH');
    individual.flush({});

    service.marcarTodasLeidas().subscribe();
    const todas = http.expectOne('/api/notifications/leer-todas/');
    expect(todas.request.method).toBe('POST');
    todas.flush({ actualizadas: 2 });
  });
});
