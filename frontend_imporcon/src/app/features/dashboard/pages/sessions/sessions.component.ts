import { Component, inject, signal, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../../../environments/environment';
import { finalize } from 'rxjs';
import { ActionDialogComponent, ActionDialogType } from '../../../../shared/components/action-dialog/action-dialog.component';

interface SesionActiva {
  id_token: number;
  user_agent: string;
  ip_origen: string;
  fecha_creacion: string;
  fecha_expiracion: string;
  ultimo_uso: string;
  estado_token: string;
  es_sesion_actual: boolean;
}
type DialogoSesion = {title:string;message:string;type:ActionDialogType;confirmText:string;cancelText:string};

@Component({
  selector: 'app-sessions',
  standalone: true,
  imports: [CommonModule, ActionDialogComponent],
  templateUrl: './sessions.component.html',
  styleUrls: ['./sessions.component.scss']
})
export class SessionsComponent implements OnInit {
  private http     = inject(HttpClient);

  sesiones    = signal<SesionActiva[]>([]);
  cargando    = signal(true);
  revocando   = signal<number | null>(null);   // id del token que se está revocando
  readonly dialogo = signal<DialogoSesion | null>(null);
  readonly procesandoDialogo = signal(false);
  private accionPendiente: (() => void) | null = null;

  private readonly base = `${environment.apiUrl}/security/sesiones`;

  ngOnInit() { this.cargarSesiones(); }

  cargarSesiones() {
    this.cargando.set(true);
    this.http.get<SesionActiva[]>(`${this.base}/`).subscribe({
      next: (data) => {
        this.sesiones.set(data);
        this.cargando.set(false);
      },
      error: (err) => {
        this.cargando.set(false);
        this.mostrarError(err,'No se pudieron cargar las sesiones activas.');
      }
    });
  }

  revocarSesion(id: number) {
    const sesion=this.sesiones().find(item=>item.id_token===id);
    if(!sesion||sesion.es_sesion_actual)return;
    const navegador=this.detectarNavegador(sesion.user_agent).nombre;
    this.accionPendiente=()=>this.ejecutarRevocacion(id);
    this.dialogo.set({title:'Cerrar sesión activa',message:`Se cerrará la sesión de ${navegador} con dirección ${sesion.ip_origen}. ¿Desea continuar?`,type:'confirm',confirmText:'Cerrar sesión',cancelText:'Cancelar'});
  }

  private ejecutarRevocacion(id: number) {
    this.revocando.set(id);
    this.procesandoDialogo.set(true);
    this.http.delete(`${this.base}/${id}/`).pipe(finalize(()=>{this.revocando.set(null);this.procesandoDialogo.set(false);})).subscribe({
      next: () => {
        this.sesiones.update(s => s.filter(x => x.id_token !== id));
        this.mostrarResultado('Sesión cerrada','La sesión seleccionada fue cerrada correctamente.');
      },
      error: (err) => this.mostrarError(err,'No se pudo cerrar la sesión seleccionada.')
    });
  }

  /** Intenta detectar el navegador desde el User-Agent */
  detectarNavegador(ua: string): { nombre: string; icono: string } {
    if (!ua) return { nombre: 'Desconocido', icono: 'bx-globe' };
    if (ua.includes('Chrome') && !ua.includes('Edg'))  return { nombre: 'Chrome',  icono: 'bxl-chrome' };
    if (ua.includes('Firefox'))  return { nombre: 'Firefox',  icono: 'bxl-firefox' };
    if (ua.includes('Safari') && !ua.includes('Chrome')) return { nombre: 'Safari', icono: 'bx-globe' };
    if (ua.includes('Edg'))      return { nombre: 'Edge',     icono: 'bx-globe' };
    if (ua.includes('Mobile'))   return { nombre: 'Móvil',    icono: 'bx-mobile' };
    return { nombre: 'Navegador', icono: 'bx-globe' };
  }

  aceptarDialogo():void{if(this.dialogo()?.type==='confirm'&&this.accionPendiente){this.accionPendiente();return;}this.cerrarDialogo();}
  cerrarDialogo():void{if(this.procesandoDialogo())return;this.dialogo.set(null);this.accionPendiente=null;}
  private mostrarResultado(title:string,message:string,type:ActionDialogType='success'):void{this.accionPendiente=null;this.procesandoDialogo.set(false);this.dialogo.set({title,message,type,confirmText:'Aceptar',cancelText:'Cancelar'});}
  private mostrarError(error:any,fallback:string):void{this.mostrarResultado('No se pudo completar la operación',error?.error?.error||error?.error?.detail||fallback,'error');}
}
