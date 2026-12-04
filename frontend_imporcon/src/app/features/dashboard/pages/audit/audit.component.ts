import { Component, inject, signal, OnInit, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../../../environments/environment';
import { UserService } from '../../../../core/services/user.service';
import { Usuario } from '../../../../core/models/user.models';

interface EventoAuditoria {
  id_auditoria: number;
  id_usuario: number | null;
  username: string | null;
  tipo_evento: string;
  severidad: 'BAJA' | 'MEDIA' | 'ALTA';
  resultado: 'EXITO' | 'FALLA';
  ip_origen: string;
  descripcion: string;
  created_at: string;
  modulo: string;
  tipo_objeto: string | null;
  objeto_id: string | null;
  motivo: string | null;
  cambios: Record<string, unknown> | null;
  contexto: Record<string, unknown> | null;
  id_correlacion: string | null;
}

interface RespuestaAuditoria {
  total: number;
  pagina: number;
  por_pagina: number;
  eventos: EventoAuditoria[];
}

interface CambioVisible {
  campo: string;
  anterior: string;
  nuevo: string;
}

@Component({
  selector: 'app-audit',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './audit.component.html',
  styleUrls: ['./audit.component.scss']
})
export class AuditComponent implements OnInit {
  private http = inject(HttpClient);
  private usuariosService = inject(UserService);

  eventos      = signal<EventoAuditoria[]>([]);
  total        = signal(0);
  paginaActual = signal(1);
  porPagina    = 20;
  cargando     = signal(true);
  errorMsg     = signal<string | null>(null);
  usuarios     = signal<Usuario[]>([]);
  detalle      = signal<EventoAuditoria | null>(null);

  // Filtros
  filtros = {
    tipo_evento: '',
    severidad:   '',
    resultado:   '',
    modulo: '',
    id_usuario: '',
    fecha_desde: '',
    fecha_hasta: '',
  };

  readonly totalPaginas = computed(() => Math.ceil(this.total() / this.porPagina));

  private readonly base = `${environment.apiUrl}/security/auditoria`;

  ngOnInit() {
    this.cargar();
    this.usuariosService.getUsuarios().subscribe({ next: (usuarios) => this.usuarios.set(usuarios) });
  }

  cargar(pagina = 1) {
    this.cargando.set(true);
    this.paginaActual.set(pagina);

    const params = new URLSearchParams({ pagina: String(pagina), por_pagina: String(this.porPagina) });
    if (this.filtros.tipo_evento) params.set('tipo_evento', this.filtros.tipo_evento);
    if (this.filtros.severidad)   params.set('severidad',   this.filtros.severidad);
    if (this.filtros.resultado)   params.set('resultado',   this.filtros.resultado);
    if (this.filtros.modulo)      params.set('modulo', this.filtros.modulo);
    if (this.filtros.id_usuario)  params.set('id_usuario', this.filtros.id_usuario);
    if (this.filtros.fecha_desde) params.set('fecha_desde', `${this.filtros.fecha_desde}T00:00:00-04:00`);
    if (this.filtros.fecha_hasta) params.set('fecha_hasta', `${this.filtros.fecha_hasta}T23:59:59-04:00`);

    this.http.get<any>(`${this.base}/?${params}`).subscribe({
      next: (res) => {
        const eventosMapeados: EventoAuditoria[] = (res.eventos || []).map((e: any) => {
          let desc = e.descripcion || '';
          if (!desc && e.detalle) {
            if (typeof e.detalle === 'string') {
              desc = e.detalle;
            } else if (typeof e.detalle === 'object') {
              desc = e.detalle.mensaje || e.detalle.motivo || e.detalle.razon || JSON.stringify(e.detalle);
            }
          }
          if (!desc) {
            const eventoLegible = (e.tipo_evento || '').toLowerCase().replace(/_/g, ' ');
            desc = `Registro de ${eventoLegible}`;
          }

          const usuario = e.username || (e.detalle && typeof e.detalle === 'object' ? e.detalle.username : null) || (e.id_usuario ? `Usuario #${e.id_usuario}` : null);

          return {
            id_auditoria: e.id_auditoria || e.id_evento,
            id_usuario: e.id_usuario,
            username: usuario,
            tipo_evento: e.tipo_evento,
            severidad: e.severidad,
            resultado: e.resultado,
            ip_origen: e.ip_origen,
            descripcion: desc,
            created_at: e.created_at || e.fecha_hora,
            modulo: e.modulo || 'SEGURIDAD',
            tipo_objeto: e.tipo_objeto,
            objeto_id: e.objeto_id,
            motivo: e.motivo,
            cambios: e.cambios,
            contexto: e.contexto,
            id_correlacion: e.id_correlacion,
          };
        });

        this.eventos.set(eventosMapeados);
        this.total.set(res.total);
        this.cargando.set(false);
      },
      error: (err) => {
        this.errorMsg.set(err.error?.error || 'No se pudo cargar la auditoría.');
        this.cargando.set(false);
      }
    });
  }

  aplicarFiltros()  { this.cargar(1); }
  limpiarFiltros()  {
    this.filtros = { tipo_evento: '', severidad: '', resultado: '', modulo: '', id_usuario: '', fecha_desde: '', fecha_hasta: '' };
    this.cargar(1);
  }
  paginaAnterior()  { if (this.paginaActual() > 1) this.cargar(this.paginaActual() - 1); }
  paginaSiguiente() { if (this.paginaActual() < this.totalPaginas()) this.cargar(this.paginaActual() + 1); }

  cssResultado(r: string): string {
    return { EXITO: 'verde', FALLA: 'rojo' }[r] ?? '';
  }
  cssSeveridad(s: string): string {
    return { BAJA: 'azul', MEDIA: 'ambar', ALTA: 'rojo' }[s] ?? '';
  }

  nombreEvento(tipo: string): string {
    const nombres: Record<string, string> = {
      LOGIN: 'Inicio de sesión', LOGOUT: 'Cierre de sesión', BLOQUEO: 'Cuenta bloqueada',
      CAMBIO_PASSWORD: 'Contraseña cambiada', CAMBIO_ESTADO: 'Estado de usuario cambiado',
      CAMBIO_EMAIL: 'Correo electrónico cambiado', BOTON_PANICO: 'Cierre general de sesiones',
      ACTIVACION_CUENTA: 'Cuenta activada', REENVIO_INVITACION: 'Invitación reenviada',
      CREACION_USUARIO: 'Usuario creado', ACTUALIZACION_USUARIO: 'Usuario actualizado',
      ACTUALIZACION_POLITICA: 'Política de seguridad actualizada', REVOCACION_SESION: 'Sesión revocada',
      OTP_GENERADO: 'Código de verificación generado', OTP_VALIDADO: 'Código de verificación validado',
      OTP_FALLIDO: 'Código de verificación rechazado', RECUPERACION_PASSWORD: 'Contraseña recuperada',
      CAMBIO_ROL: 'Rol de usuario cambiado', MODIFICACION_PERMISOS: 'Permisos modificados',
      PRODUCTO_CREADO: 'Producto creado', PRODUCTO_MODIFICADO: 'Producto modificado',
      PRODUCTO_DESACTIVADO: 'Producto desactivado', RECEPCION_REGISTRADA: 'Recepción registrada',
      RECEPCION_CORREGIDA: 'Recepción corregida', INVENTARIO_AJUSTADO: 'Inventario ajustado',
      INVENTARIO_PERDIDA: 'Pérdida de inventario', INVENTARIO_RECUPERACION: 'Inventario recuperado',
      INVENTARIO_CORRECCION: 'Inventario corregido', VENTA_CONFIRMADA: 'Venta confirmada',
      COBRO_REGISTRADO: 'Cobro registrado', COBRO_ANULADO: 'Cobro anulado',
      CREACION_CLIENTE: 'Cliente creado', ACTUALIZACION_CLIENTE: 'Cliente actualizado',
      CREDITO_CLIENTE: 'Crédito de cliente actualizado', ESTADO_CLIENTE: 'Estado de cliente cambiado',
      DESCUENTO_CLIENTE: 'Descuento de cliente actualizado',
    };
    return nombres[tipo] || this.etiquetaCampo(tipo);
  }

  nombreModulo(modulo: string): string {
    const nombres: Record<string, string> = {
      SEGURIDAD: 'Seguridad', PRODUCTOS: 'Productos', ABASTECIMIENTO: 'Abastecimiento',
      INVENTARIO: 'Inventario', VENTAS: 'Ventas', COBROS: 'Cobros', CLIENTES: 'Clientes',
    };
    return nombres[modulo] || this.etiquetaCampo(modulo);
  }

  elementoAfectado(evento: EventoAuditoria): string {
    if (!evento.tipo_objeto) return 'No corresponde';
    const tipo = this.etiquetaCampo(evento.tipo_objeto);
    return evento.objeto_id ? `${tipo} N.º ${evento.objeto_id}` : tipo;
  }

  metodoAcceso(evento: EventoAuditoria): string | null {
    if (evento.tipo_evento !== 'LOGIN') return null;
    return evento.descripcion.toLocaleLowerCase().includes('sin 2fa')
      ? 'Acceso sin verificación en dos pasos'
      : 'Acceso con verificación en dos pasos';
  }

  cambiosVisibles(cambios: Record<string, unknown> | null): CambioVisible[] {
    if (!cambios) return [];
    const antes = this.esRegistro(cambios['antes']) ? cambios['antes'] as Record<string, unknown> : null;
    const despues = this.esRegistro(cambios['despues']) ? cambios['despues'] as Record<string, unknown> : null;
    if (antes || despues) {
      const campos = new Set([...Object.keys(antes || {}), ...Object.keys(despues || {})]);
      return [...campos].map(campo => ({
        campo: this.etiquetaCampo(campo),
        anterior: this.valorLegible(antes?.[campo]),
        nuevo: this.valorLegible(despues?.[campo]),
      }));
    }
    return Object.entries(cambios).map(([campo, valor]) => ({
      campo: this.etiquetaCampo(campo), anterior: '—', nuevo: this.valorLegible(valor),
    }));
  }

  navegador(contexto: Record<string, unknown> | null): string | null {
    const agente = typeof contexto?.['user_agent'] === 'string' ? contexto['user_agent'] : '';
    if (!agente) return null;
    const navegador = agente.includes('Edg/') ? 'Microsoft Edge'
      : agente.includes('Chrome/') ? 'Google Chrome'
      : agente.includes('Firefox/') ? 'Mozilla Firefox'
      : agente.includes('Safari/') ? 'Safari' : 'Navegador no identificado';
    const sistema = agente.includes('Windows') ? 'Windows'
      : agente.includes('Android') ? 'Android'
      : /iPhone|iPad/.test(agente) ? 'iOS'
      : agente.includes('Mac OS') ? 'macOS'
      : agente.includes('Linux') ? 'Linux' : null;
    return sistema ? `${navegador} en ${sistema}` : navegador;
  }

  datoContexto(evento: EventoAuditoria, clave: string): string | null {
    const valor = evento.contexto?.[clave];
    return valor === undefined || valor === null || valor === '' ? null : String(valor);
  }

  private etiquetaCampo(campo: string): string {
    const especiales: Record<string, string> = {
      id_rol: 'Rol', nombre_completo: 'Nombre completo', estado_usuario: 'Estado del usuario',
      permiso_agregado: 'Permiso agregado', permiso_revocado: 'Permiso revocado',
      descripcion: 'Descripción', activo: 'Estado activo', precio: 'Precio',
    };
    if (especiales[campo]) return especiales[campo];
    const texto = campo.toLocaleLowerCase().replace(/_/g, ' ');
    return texto.charAt(0).toLocaleUpperCase() + texto.slice(1);
  }

  private valorLegible(valor: unknown): string {
    if (valor === undefined || valor === null || valor === '') return '—';
    if (typeof valor === 'boolean') return valor ? 'Sí' : 'No';
    if (Array.isArray(valor)) return valor.map(item => this.valorLegible(item)).join(', ');
    if (this.esRegistro(valor)) {
      return Object.entries(valor)
        .map(([clave, dato]) => `${this.etiquetaCampo(clave)}: ${this.valorLegible(dato)}`)
        .join(' · ');
    }
    return String(valor);
  }

  private esRegistro(valor: unknown): valor is Record<string, unknown> {
    return typeof valor === 'object' && valor !== null && !Array.isArray(valor);
  }

  abrirDetalle(evento: EventoAuditoria) { this.detalle.set(evento); }
  cerrarDetalle() { this.detalle.set(null); }
}
