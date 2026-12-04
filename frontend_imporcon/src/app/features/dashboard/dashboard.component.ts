import { Component, computed, DestroyRef, inject, signal, HostListener, OnInit, OnDestroy } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Router, RouterOutlet, RouterLink, RouterLinkActive } from '@angular/router';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { TokenService } from '../../core/services/token.service';
import { AuthService } from '../../core/services/auth.service';
import { InactividadService } from '../../core/services/inactividad.service';
import { environment } from '../../../environments/environment';
import { catchError, EMPTY, exhaustMap, filter, finalize, timer } from 'rxjs';
import { ActionDialogComponent, ActionDialogType } from '../../shared/components/action-dialog/action-dialog.component';
import { NotificationService } from '../../core/services/notification.service';
import { Notificacion } from '../../core/models/notification.models';

/** Representa un ítem de navegación en el sidebar */
export interface NavItem {
  icon: string;       // Clase de Boxicons (ej. 'bxs-home')
  label: string;      // Etiqueta visible
  route: string;      // Ruta Angular
  badge?: number;     // Número de notificaciones opcionales
  section?: string;   // Grupo de sección (para separadores visuales)
}

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule, RouterOutlet, RouterLink, RouterLinkActive, ActionDialogComponent],
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss'],
})
export class DashboardComponent implements OnInit, OnDestroy {
  // ── Dependencias ──────────────────────────────────────────────────────────
  private readonly tokenService      = inject(TokenService);
  private readonly authService       = inject(AuthService);
  private readonly inactividadSvc    = inject(InactividadService);
  private readonly http              = inject(HttpClient);
  private readonly notificationSvc   = inject(NotificationService);
  private readonly router            = inject(Router);
  private readonly destroyRef        = inject(DestroyRef);
  private readonly policyUrl         = `${environment.apiUrl}/security/politica/`;

  // ── Estado de la UI ───────────────────────────────────────────────────────
  readonly sidebarCollapsed    = signal<boolean>(false);
  readonly mobileOpen          = signal<boolean>(false);
  readonly notificationsOpen   = signal<boolean>(false);
  readonly userMenuOpen        = signal<boolean>(false);
  readonly activeModule        = signal<string>('Inicio');
  readonly dialogoSesion       = signal<{title:string;message:string;type:ActionDialogType;confirmText:string;cancelText:string}|null>(null);
  readonly cerrandoSesion      = signal(false);
  readonly notificacionesPendientes = signal(0);
  readonly cargandoNotificaciones = signal(false);

  // ── Datos del usuario (reactivos) ─────────────────────────────────────────
  readonly usuario  = this.tokenService.usuarioActual;
  readonly esAdmin  = computed(() => this.usuario()?.nombre_rol === 'ADMINISTRADOR');
  readonly esEncargado = computed(() => this.usuario()?.nombre_rol === 'ENCARGADO');
  readonly nombreRol = computed(() => {
    const etiquetas: Record<string, string> = {
      ADMINISTRADOR: 'Administrador',
      ENCARGADO: 'Encargado',
      AUXILIAR: 'Auxiliar',
    };
    return etiquetas[this.usuario()?.nombre_rol ?? ''] ?? 'Usuario';
  });
  readonly iniciales = computed(() => {
    const nombre = this.usuario()?.nombre_completo ?? '';
    return nombre
      .split(' ')
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase() ?? '')
      .join('');
  });

  // ── Navegación del Administrador ──────────────────────────────────────────
  readonly navAdmin: NavItem[] = [
    { icon: 'bxs-home',            label: 'Inicio',                 route: '/dashboard/inicio',             section: 'Principal'    },
    { icon: 'bxs-package',         label: 'Productos',              route: '/dashboard/productos',          section: 'Operaciones'  },
    { icon: 'bxs-ship',            label: 'Abastecimiento',         route: '/dashboard/importaciones',      section: 'Operaciones'  },
    { icon: 'bxs-layer',           label: 'Inventario',             route: '/dashboard/inventario',         section: 'Operaciones'  },
    { icon: 'bxs-cart-alt',        label: 'Ventas',                 route: '/dashboard/ventas/ventas',      section: 'Operaciones'  },
    { icon: 'bxs-group',           label: 'Clientes',               route: '/dashboard/clientes',           section: 'Operaciones'  },
    { icon: 'bxs-bar-chart-alt-2',  label: 'Reportes',               route: '/dashboard/reportes',           section: 'Análisis'     },
    { icon: 'bxs-analyse',         label: 'Análisis Predictivo',    route: '/dashboard/analitica',          section: 'Análisis'     },
    { icon: 'bxs-user-detail',     label: 'Gestión de Usuarios',    route: '/dashboard/usuarios',           section: 'Sistema'      },
    { icon: 'bxs-report',          label: 'Registro de Auditoría',  route: '/dashboard/auditoria',          section: 'Sistema'      },
    { icon: 'bxs-shield',          label: 'Política de Seguridad',  route: '/dashboard/politica-seguridad', section: 'Sistema'      },
    { icon: 'bxs-cog',             label: 'Configuración General',  route: '/dashboard/configuracion',      section: 'Sistema'      },
  ];

  // ── Navegación del Encargado ──────────────────────────────────────────────
  readonly navEncargado: NavItem[] = [
    { icon: 'bxs-home',            label: 'Inicio',                 route: '/dashboard/ventas/preparacion', section: 'Principal'   },
    { icon: 'bxs-package',         label: 'Productos',              route: '/dashboard/productos',     section: 'Operaciones' },
    { icon: 'bxs-ship',            label: 'Abastecimiento',         route: '/dashboard/recepcion',     section: 'Operaciones' },
    { icon: 'bxs-layer',           label: 'Inventario',             route: '/dashboard/inventario',    section: 'Operaciones' },
    { icon: 'bxs-cart-alt',        label: 'Ventas',                 route: '/dashboard/ventas/ventas', section: 'Operaciones' },
  ];

  readonly navAuxiliar: NavItem[] = [
    { icon: 'bxs-home',     label: 'Inicio', route: '/dashboard/ventas/preparacion', section: 'Principal'   },
    { icon: 'bxs-cart-alt', label: 'Ventas', route: '/dashboard/ventas/preparacion', section: 'Operaciones' },
  ];

  /** Items de navegación según el rol activo */
  readonly navItems = computed<NavItem[]>(() =>
    this.esAdmin()
      ? this.navAdmin
      : (this.esEncargado() ? this.navEncargado : this.navAuxiliar)
  );

  /** Secciones únicas del menú (para los separadores) */
  readonly secciones = computed<string[]>(() => {
    const seen = new Set<string>();
    return this.navItems()
      .map((i) => i.section ?? '')
      .filter((s) => s && !seen.has(s) && seen.add(s));
  });

  /** Items agrupados por sección */
  itemsPorSeccion(seccion: string): NavItem[] {
    return this.navItems().filter((i) => i.section === seccion);
  }

  // ── Notificaciones mock ───────────────────────────────────────────────────
  readonly notificaciones = signal<Notificacion[]>([]);

  // ── Acciones de la UI ──────────────────────────────────────────────────────
  toggleSidebar(): void {
    this.sidebarCollapsed.update((v) => !v);
  }

  toggleMobile(): void {
    this.mobileOpen.update((v) => !v);
  }

  toggleNotifications(): void {
    this.notificationsOpen.update((v) => !v);
    this.userMenuOpen.set(false);
    if (this.notificationsOpen()) this.cargarNotificaciones();
  }

  toggleUserMenu(): void {
    this.userMenuOpen.update((v) => !v);
    this.notificationsOpen.set(false);
  }

  setActiveModule(label: string): void {
    this.activeModule.set(label);
    this.mobileOpen.set(false);
  }

  ngOnInit(): void {
    if (this.esAdmin()) this.iniciarActualizacionNotificaciones();
    // Obtener la política de seguridad para iniciar el timer de inactividad
    // con el valor real configurado por el Administrador.
    this.http.get<{ tiempo_inactividad_min: number }>(this.policyUrl).subscribe({
      next: (politica) => {
        this.inactividadSvc.iniciar(politica.tiempo_inactividad_min);
      },
      error: () => {
        // Si la política no se puede obtener, usar 60 minutos como valor seguro.
        this.inactividadSvc.iniciar(90);
      },
    });
  }

  cargarContadorNotificaciones(): void {
    this.notificationSvc.contador().subscribe({
      next: (respuesta) => this.notificacionesPendientes.set(respuesta.no_leidas),
    });
  }

  iniciarActualizacionNotificaciones(): void {
    timer(0, 60_000).pipe(
      filter(() => document.visibilityState === 'visible'),
      exhaustMap(() => this.notificationSvc.contador().pipe(catchError(() => EMPTY))),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe((respuesta) => this.notificacionesPendientes.set(respuesta.no_leidas));
  }

  cargarNotificaciones(): void {
    if (!this.esAdmin() || this.cargandoNotificaciones()) return;
    this.cargandoNotificaciones.set(true);
    this.notificationSvc.listarNoLeidas().pipe(
      finalize(() => this.cargandoNotificaciones.set(false)),
    ).subscribe({
      next: (respuesta) => {
        this.notificaciones.set(respuesta.resultados);
        this.notificacionesPendientes.set(respuesta.paginacion.total);
      },
    });
  }

  abrirNotificacion(notificacion: Notificacion): void {
    this.notificationSvc.marcarLeida(notificacion.id_notificacion).subscribe({
      next: () => {
        this.notificaciones.update((actuales) => actuales.filter((item) => item.id_notificacion !== notificacion.id_notificacion));
        this.notificacionesPendientes.update((cantidad) => Math.max(0, cantidad - 1));
        this.notificationsOpen.set(false);
        if (notificacion.ruta) this.router.navigateByUrl(notificacion.ruta);
      },
    });
  }

  marcarTodasLeidas(): void {
    this.notificationSvc.marcarTodasLeidas().subscribe({
      next: () => {
        this.notificaciones.set([]);
        this.notificacionesPendientes.set(0);
      },
    });
  }

  iconoNotificacion(notificacion: Notificacion): string {
    const iconos: Record<Notificacion['tipo'], string> = {
      stock_bajo: 'bxs-error',
      producto_agotado: 'bxs-x-circle',
      pedido_preparado: 'bxs-check-circle',
      cuota_vencida: 'bxs-wallet',
      llegada_proxima: 'bxs-ship',
    };
    return iconos[notificacion.tipo];
  }

  tiempoNotificacion(fecha: string): string {
    const minutos = Math.max(0, Math.floor((Date.now() - new Date(fecha).getTime()) / 60000));
    if (minutos < 1) return 'Ahora';
    if (minutos < 60) return `Hace ${minutos} min`;
    const horas = Math.floor(minutos / 60);
    if (horas < 24) return `Hace ${horas} h`;
    return `Hace ${Math.floor(horas / 24)} día(s)`;
  }

  ngOnDestroy(): void {
    this.inactividadSvc.detener();
  }

  cerrarSesion(): void {
    this.cerrandoSesion.set(true);
    this.authService.cerrarSesion().pipe(finalize(()=>this.cerrandoSesion.set(false))).subscribe({
      error:(error)=>{
        this.dialogoSesion.set({title:'No se pudo cerrar la sesión',message:error?.error?.error||'No fue posible cerrar la sesión. Intente nuevamente.',type:'error',confirmText:'Aceptar',cancelText:'Cancelar'});
      }
    });
  }

  confirmarCerrarSesion(): void {
    this.userMenuOpen.set(false);
    this.dialogoSesion.set({title:'Cerrar sesión',message:'¿Está seguro de que desea cerrar su sesión actual?',type:'confirm',confirmText:'Cerrar sesión',cancelText:'Cancelar'});
  }

  aceptarDialogoSesion():void{if(this.dialogoSesion()?.type==='confirm'){this.cerrarSesion();return;}this.cerrarDialogoSesion();}
  cerrarDialogoSesion():void{if(this.cerrandoSesion())return;this.dialogoSesion.set(null);}

  /** Cierra los dropdowns al hacer clic fuera de ellos */
  @HostListener('document:click', ['$event'])
  onDocumentClick(event: Event): void {
    const target = event.target as HTMLElement;
    if (!target.closest('.notif-btn') && !target.closest('.notif-dropdown')) {
      this.notificationsOpen.set(false);
    }
    if (!target.closest('.user-btn') && !target.closest('.user-dropdown')) {
      this.userMenuOpen.set(false);
    }
  }
}
