import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { of } from 'rxjs';

import {
  FamiliaPredictiva,
  RecomendacionCompraFamilia,
  ResultadoNecesidadCompra,
} from '../../../../core/models/forecasting.models';
import { ForecastingService } from '../../../../core/services/forecasting.service';
import { SupplyService } from '../../../../core/services/supply.service';
import { ForecastingComponent } from './forecasting.component';

describe('ForecastingComponent', () => {
  let fixture: ComponentFixture<ForecastingComponent>;
  let component: ForecastingComponent;
  let forecastingApi: jasmine.SpyObj<ForecastingService>;

  const familia = (codigo: string): FamiliaPredictiva => ({
    id_familia_predictiva: codigo === 'GLOBOS_LATEX' ? 1 : 2,
    codigo,
    nombre: codigo,
    descripcion: '',
    activa: true,
  });

  const recomendacion = (
    codigo: string,
    productos: Array<{ id: number; porcentaje: string }>,
  ): RecomendacionCompraFamilia => ({
    familia: codigo,
    demanda_hasta_llegada: 100,
    demanda_cobertura: 50,
    limite_inferior_cobertura: 40,
    limite_superior_cobertura: 70,
    stock_fisico: 0,
    cantidad_reservada: 0,
    stock_disponible: 0,
    stock_minimo: 0,
    ingresos_antes_llegada: 0,
    ingresos_durante_cobertura: 0,
    stock_proyectado_llegada: -100,
    necesidad_recomendada_base: 150,
    estado_modelo: 'cautela',
    estado_calculo: 'calculada',
    origen_distribucion: 'historial_ventas',
    suma_participacion: '100.0000',
    advertencias: [],
    productos: productos.map((item) => ({
      producto_id: item.id,
      codigo_interno: `PROD-${item.id}`,
      nombre: `Producto ${item.id}`,
      ventas_comparables: 10,
      producto_nuevo_sin_historial: false,
      participacion_porcentual: item.porcentaje,
      cantidad_objetivo_base: 75,
      presentacion_id: item.id,
      presentacion_nombre: 'Caja',
      factor_base: 1,
      cantidad_presentaciones: 75,
      cantidad_compra_base: 75,
      excedente_empaque_base: 0,
    })),
  });

  beforeEach(async () => {
    forecastingApi = jasmine.createSpyObj<ForecastingService>('ForecastingService', [
      'listarFamilias',
      'listarModelos',
      'calcularNecesidadCompra',
      'guardarPlanificacion',
      'crearBorradorPedido',
    ]);
    const supplyApi = jasmine.createSpyObj<SupplyService>('SupplyService', ['listarAgentes']);
    const router = jasmine.createSpyObj<Router>('Router', ['navigate']);

    forecastingApi.listarFamilias.and.returnValue(
      of({ familias: [familia('GLOBOS_LATEX'), familia('HALLOWEEN_EXCLUSIVO')] }),
    );
    forecastingApi.listarModelos.and.returnValue(
      of([
        {
          familia: 'GLOBOS_LATEX',
          transformacion: 'original',
          fecha_corte: '2026-11-23',
          estado: 'cautela',
          origen_datos: 'sintetico_demo',
          regresores: [],
          wape: '43.7235',
          sesgo: '26.9893',
        },
      ]),
    );
    supplyApi.listarAgentes.and.returnValue(of({ agentes: [] }));

    await TestBed.configureTestingModule({
      imports: [ForecastingComponent],
      providers: [
        { provide: ForecastingService, useValue: forecastingApi },
        { provide: SupplyService, useValue: supplyApi },
        { provide: Router, useValue: router },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(ForecastingComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('solo ofrece familias que tienen un modelo predictivo disponible', () => {
    expect(component.familias().map((item) => item.codigo)).toEqual(['GLOBOS_LATEX']);
  });

  it('conserva las distribuciones manuales de otras familias al recalcular', () => {
    const globos = recomendacion('GLOBOS_LATEX', [
      { id: 1, porcentaje: '60.0000' },
      { id: 2, porcentaje: '40.0000' },
    ]);
    const mesa = recomendacion('MESA_DESECHABLE', [
      { id: 3, porcentaje: '70.0000' },
      { id: 4, porcentaje: '30.0000' },
    ]);
    const resultado: ResultadoNecesidadCompra = {
      fecha_estimada_llegada: '2027-02-10',
      fecha_inicio_pronostico: '2026-11-30',
      fecha_inicio_cobertura: '2027-02-15',
      semanas_cobertura: 4,
      recomendaciones: [globos, mesa],
    };
    component.fechaEstimadaLlegada = '2027-02-10';
    component.familiasSeleccionadas.set(new Set(['GLOBOS_LATEX', 'MESA_DESECHABLE']));
    component.resultado.set(resultado);
    component.marcarManual('GLOBOS_LATEX', 1, 60);
    component.marcarManual('GLOBOS_LATEX', 2, 40);
    component.marcarManual('MESA_DESECHABLE', 3, 70);
    component.marcarManual('MESA_DESECHABLE', 4, 30);
    forecastingApi.calcularNecesidadCompra.and.returnValue(of(resultado));

    component.aplicarDistribucion(globos);

    const solicitud = forecastingApi.calcularNecesidadCompra.calls.mostRecent().args[0];
    expect(solicitud.distribuciones_manuales?.map((item) => item.familia)).toEqual([
      'GLOBOS_LATEX',
      'MESA_DESECHABLE',
    ]);
  });

  it('descarta un análisis anterior cuando cambian sus parámetros', () => {
    component.resultado.set({
      fecha_estimada_llegada: '2027-02-10',
      fecha_inicio_pronostico: '2026-11-30',
      fecha_inicio_cobertura: '2027-02-15',
      semanas_cobertura: 4,
      recomendaciones: [],
    });

    component.invalidarGuardado(true);

    expect(component.resultado()).toBeNull();
  });

  it('muestra una única cantidad recomendada en piezas sin columnas de cajas', () => {
    component.resultado.set({
      fecha_estimada_llegada: '2027-02-10',
      fecha_inicio_pronostico: '2026-11-30',
      fecha_inicio_cobertura: '2027-02-15',
      semanas_cobertura: 4,
      recomendaciones: [recomendacion('GLOBOS_LATEX', [{ id: 1, porcentaje: '100.0000' }])],
    });
    component['cargarParticipaciones'](component.resultado()!);
    fixture.detectChanges();

    const texto = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(texto).toContain('Cantidad recomendada (piezas)');
    expect(texto).toContain('piezas para comprar');
    expect(texto).not.toContain('Compra sugerida');
    expect(texto).not.toContain('Factor 1');
    expect(texto).not.toContain('Participación editable');
    expect(texto).not.toContain('En tránsito');
    expect(texto).not.toContain('Modelo demostrativo entrenado');
    expect(texto).not.toContain('no incluye conversiones a cajas');
  });
});
