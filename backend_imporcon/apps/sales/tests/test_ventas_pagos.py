from decimal import Decimal
from datetime import timedelta

from django.utils import timezone

from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.models import ModeloMovimientoInventario
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.sales.application.dtos import RegistrarPreparacionDTO
from apps.sales.application.sales_dtos import (
    AplicacionPagoDTO,
    ConfirmarVentaDTO,
    CrearPlanPagoDTO,
    LineaVentaDTO,
    MedioPagoDTO,
    PlanPagoConfirmacionDTO,
    RegistrarPagoDTO,
)
from apps.sales.application.sales_services import VentasService
from apps.sales.domain.exceptions import ConflictoVenta, ReglaVenta
from apps.sales.infrastructure.repositories import IntegracionesPedidosDjango, RelojDjango
from apps.sales.infrastructure.sales_documents import recibo_pago, ticket_venta
from apps.sales.infrastructure.sales_repository import RepositorioVentas, UnitOfWorkVentasDjango
from apps.sales.infrastructure.models import (
    ModeloAplicacionCuota,
    ModeloCuotaPlanPago,
    ModeloPlanPago,
)
from apps.sales.tests.test_pedidos_reservas import TestPedidosReservas
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.models import ModeloAuditoriaAcceso


class TestVentasPagos(TestPedidosReservas):
    def setUp(self):
        super().setUp()
        self.repo_ventas = RepositorioVentas()
        self.ventas = VentasService(
            self.repo_ventas, IntegracionesPedidosDjango(),
            InventarioService(RepositorioInventario(), self.servicio.repo),
            UnitOfWorkVentasDjango(), RelojDjango(),
        )

    def venta_dto(self, clave, condicion="contado", cantidad=10, descuento=Decimal("20.00"), medios=None,
                  frecuencia="mensual", numero_cuotas=1, tasa=Decimal("0.00")):
        total = Decimal("4.00") if cantidad == 10 and descuento == Decimal("20.00") else Decimal("0.00")
        return ConfirmarVentaDTO(
            cliente_id=self.cliente.pk, condicion_pago=condicion,
            descuento_aplicado=descuento, identidad_verificada=True,
            clave_idempotencia=clave,
            lineas=[LineaVentaDTO(self.producto["id_producto"], self.base["id_presentacion"], cantidad)],
            medios=medios if medios is not None else ([MedioPagoDTO("efectivo", total, Decimal("10.00"))] if condicion == "contado" else []),
            plan_pago=PlanPagoConfirmacionDTO(
                frecuencia, numero_cuotas, timezone.localdate() + timedelta(days=1), tasa,
            ) if condicion == "credito" else None,
        )

    def test_venta_rapida_congela_precio_descuento_pago_y_salida(self):
        antes = ModeloMovimientoInventario.objects.count()
        venta = self.ventas.confirmar_rapida(self.venta_dto("venta-rapida-1"), self.admin.pk)
        self.assertRegex(venta["codigo"], r"^NV-2026-\d{6}$")
        self.assertEqual(venta["total_neto"], "4.00")
        self.assertEqual(venta["estado_pago"], "pagada")
        self.assertEqual(venta["detalles"][0]["precio_base"], "0.50")
        self.assertEqual(ModeloMovimientoInventario.objects.count(), antes + 1)
        self.assertIsNotNone(venta["operacion_inventario_id"])

    def test_venta_y_cobro_se_auditan_en_la_misma_operacion(self):
        servicio = VentasService(
            self.repo_ventas, IntegracionesPedidosDjango(),
            InventarioService(RepositorioInventario(), self.servicio.repo),
            UnitOfWorkVentasDjango(), RelojDjango(),
            auditoria=RegistradorAuditoriaDual(),
        )
        venta = servicio.confirmar_rapida(self.venta_dto("venta-auditada"), self.admin.pk)
        evento_venta = ModeloAuditoriaAcceso.objects.get(
            tipo_evento="VENTA_CONFIRMADA", objeto_id=str(venta["id_venta"]),
        )
        evento_cobro = ModeloAuditoriaAcceso.objects.get(
            tipo_evento="COBRO_REGISTRADO", modulo="COBROS",
        )
        self.assertEqual(evento_venta.id_usuario_id, self.admin.pk)
        self.assertEqual(evento_venta.contexto["operacion_inventario_id"], venta["operacion_inventario_id"])
        self.assertEqual(evento_cobro.id_usuario_id, self.admin.pk)

    def test_venta_ignora_descuento_enviado_y_aplica_el_configurado_del_cliente(self):
        dto = self.venta_dto("descuento-controlado-cliente")
        dto.descuento_aplicado = Decimal("50.00")

        venta = self.ventas.confirmar_rapida(dto, self.admin.pk)

        self.assertEqual(venta["descuento_habitual_snapshot"], "20.00")
        self.assertEqual(venta["descuento_aplicado"], "20.00")
        self.assertEqual(venta["total_neto"], "4.00")

    def test_listado_filtra_por_fecha_y_resume_el_monto_filtrado(self):
        self.ventas.confirmar_rapida(self.venta_dto("venta-resumen-hoy"), self.admin.pk)
        hoy = timezone.localdate()

        pagina = self.repo_ventas.listar_ventas({
            "fecha_desde": hoy, "fecha_hasta": hoy, "pagina": 1, "tamano": 5,
        })

        self.assertEqual(pagina["metricas"]["ventas_filtradas"], 1)
        self.assertEqual(Decimal(pagina["metricas"]["monto_filtrado"]), Decimal("4.00"))

    def test_identidad_descuento_y_contado_son_estrictos(self):
        dto = self.venta_dto("sin-identidad")
        dto.identidad_verificada = False
        with self.assertRaises(ReglaVenta):
            self.ventas.confirmar_rapida(dto, self.admin.pk)
        dto = self.venta_dto("descuento-excepcional", descuento=Decimal("10.00"), medios=[])
        with self.assertRaises(ReglaVenta):
            self.ventas.confirmar_rapida(dto, self.admin.pk)

    def test_venta_admite_un_solo_medio_de_pago(self):
        dto = self.venta_dto("dos-medios", medios=[
            MedioPagoDTO("efectivo", Decimal("2.00"), Decimal("2.00")),
            MedioPagoDTO("qr", Decimal("2.00"), Decimal("2.00")),
        ])
        with self.assertRaisesMessage(ReglaVenta, "Seleccione un solo medio de pago."):
            self.ventas.confirmar_rapida(dto, self.admin.pk)

    def test_credito_exige_y_crea_plan_en_la_confirmacion(self):
        dto = self.venta_dto("credito-1", condicion="credito")
        dto.plan_pago = None
        with self.assertRaises(ReglaVenta):
            self.ventas.confirmar_rapida(dto, self.admin.pk)
        dto.clave_idempotencia = "credito-1-con-plan"
        dto.plan_pago = PlanPagoConfirmacionDTO(
            "mensual", 1, timezone.localdate() + timedelta(days=1), Decimal("0.00"),
        )
        venta = self.ventas.confirmar_rapida(dto, self.admin.pk)
        self.assertEqual(venta["estado_pago"], "sin_pago")
        self.assertEqual(venta["saldo"], venta["total_neto"])
        self.assertEqual(venta["plan_pago"]["numero_cuotas"], 1)

    def test_pago_inicial_reduce_el_capital_del_plan_obligatorio(self):
        dto = self.venta_dto(
            "credito-con-inicial", condicion="credito", numero_cuotas=3,
            medios=[MedioPagoDTO("efectivo", Decimal("1.00"), Decimal("5.00"))],
        )
        venta = self.ventas.confirmar_rapida(dto, self.admin.pk)
        self.assertEqual(venta["pagado"], "1.00")
        self.assertEqual(venta["plan_pago"]["capital_financiado"], "3.00")
        self.assertEqual(venta["plan_pago"]["numero_cuotas"], 3)

    def test_limite_de_cantidad_rechaza_un_tercer_credito_activo(self):
        self.ventas.confirmar_rapida(self.venta_dto("limite-cantidad-1", condicion="credito"), self.admin.pk)
        self.ventas.confirmar_rapida(self.venta_dto("limite-cantidad-2", condicion="credito"), self.admin.pk)

        with self.assertRaisesMessage(ReglaVenta, "2 creditos activos"):
            self.ventas.confirmar_rapida(
                self.venta_dto("limite-cantidad-3", condicion="credito"), self.admin.pk
            )

    def test_limite_monetario_considera_la_deuda_y_el_pago_inicial(self):
        self.cliente.limite_credito_bs = Decimal("5.00")
        self.cliente.save(update_fields=["limite_credito_bs"])
        self.ventas.confirmar_rapida(self.venta_dto("limite-monto-1", condicion="credito"), self.admin.pk)

        with self.assertRaisesMessage(ReglaVenta, "Cupo disponible: Bs 1.00"):
            self.ventas.confirmar_rapida(
                self.venta_dto("limite-monto-2", condicion="credito"), self.admin.pk
            )

        dto = self.venta_dto(
            "limite-monto-con-inicial", condicion="credito",
            medios=[MedioPagoDTO("efectivo", Decimal("3.00"), Decimal("3.00"))],
        )
        venta = self.ventas.confirmar_rapida(dto, self.admin.pk)
        self.assertEqual(venta["saldo"], "1.00")

    def test_limite_monetario_incluye_intereses_del_plan(self):
        self.cliente.limite_credito_bs = Decimal("4.30")
        self.cliente.save(update_fields=["limite_credito_bs"])

        with self.assertRaisesMessage(ReglaVenta, "limite de credito"):
            self.ventas.confirmar_rapida(
                self.venta_dto(
                    "limite-con-interes", condicion="credito", numero_cuotas=1,
                    tasa=Decimal("10.00"),
                ),
                self.admin.pk,
            )

    def test_opciones_muestra_uso_y_cupo_crediticio(self):
        self.ventas.confirmar_rapida(self.venta_dto("opciones-credito", condicion="credito"), self.admin.pk)
        cliente = next(
            c for c in self.ventas.opciones()["clientes"] if c["id_cliente"] == self.cliente.pk
        )
        self.assertEqual(cliente["creditos_activos"], 1)
        self.assertEqual(cliente["limite_creditos_activos"], 2)
        self.assertEqual(cliente["deuda_total"], "4.00")
        self.assertEqual(cliente["cupo_credito_disponible_bs"], "4996.00")
        self.assertTrue(cliente["puede_nuevo_credito"])

    def test_credito_totalmente_pagado_debe_registrarse_como_contado(self):
        dto = self.venta_dto(
            "credito-pagado-total", condicion="credito",
            medios=[MedioPagoDTO("efectivo", Decimal("4.00"), Decimal("5.00"))],
        )
        with self.assertRaises(ReglaVenta):
            self.ventas.confirmar_rapida(dto, self.admin.pk)

    def test_pago_fifo_y_cambio(self):
        uno = self.ventas.confirmar_rapida(self.venta_dto("credito-fifo-1", condicion="credito"), self.admin.pk)
        dos = self.ventas.confirmar_rapida(self.venta_dto("credito-fifo-2", condicion="credito"), self.admin.pk)
        pago = self.ventas.registrar_pago(RegistrarPagoDTO(
            cliente_id=self.cliente.pk, tipo="abono", clave_idempotencia="abono-fifo",
            medios=[MedioPagoDTO("efectivo", Decimal("6.00"), Decimal("10.00"))],
        ), self.admin.pk)
        self.assertEqual(pago["medios"][0]["cambio"], "4.00")
        self.assertEqual(pago["aplicaciones"][0]["venta_id"], uno["id_venta"])
        self.assertEqual(len(pago["aplicaciones"]), 2)
        self.assertEqual(self.ventas.detalle(uno["id_venta"])["estado_pago"], "pagada")
        self.assertEqual(self.ventas.detalle(dos["id_venta"])["saldo"], "2.00")

    def test_conversion_de_pedido_preparado_es_unica(self):
        pedido = self.confirmar(1)
        self.pedidos.escanear(RegistrarPreparacionDTO(pedido["id_pedido"], self.admin.pk, "preparar-conversion", codigo="IMP-E000001"))
        self.pedidos.finalizar(pedido["id_pedido"], self.admin.pk)
        dto = ConfirmarVentaDTO(
            cliente_id=0, pedido_id=pedido["id_pedido"], condicion_pago="contado",
            descuento_aplicado=Decimal("20.00"), identidad_verificada=True,
            clave_idempotencia="convertir-1", medios=[MedioPagoDTO("efectivo", Decimal("4.80"), Decimal("5.00"))],
        )
        venta = self.ventas.convertir_pedido(dto, self.admin.pk)
        self.assertEqual(venta["pedido_id"], pedido["id_pedido"])
        self.assertEqual(self.pedidos.detalle(pedido["id_pedido"])["estado"], "convertido_venta")
        repetida = self.ventas.convertir_pedido(dto, self.admin.pk)
        self.assertEqual(repetida["id_venta"], venta["id_venta"])

    def test_ticket_y_recibo_son_pdf_no_fiscal(self):
        venta = self.ventas.confirmar_rapida(self.venta_dto("documentos-1"), self.admin.pk)
        pago = self.repo_ventas.listar_pagos(self.cliente.pk)[0]
        self.assertTrue(ticket_venta(venta).startswith(b"%PDF"))
        self.assertTrue(recibo_pago(pago).startswith(b"%PDF"))

    def test_plan_mensual_distribuye_capital_interes_y_fechas(self):
        venta = self.ventas.confirmar_rapida(self.venta_dto(
            "credito-plan", condicion="credito", numero_cuotas=2, tasa=Decimal("5.00"),
        ), self.admin.pk)
        inicio = timezone.localdate() + timedelta(days=1)
        plan = venta["plan_pago"]
        self.assertEqual(plan["capital_financiado"], "4.00")
        self.assertEqual(plan["interes_total"], "0.40")
        self.assertEqual(plan["total_plan"], "4.40")
        self.assertEqual(len(plan["cuotas"]), 2)
        self.assertEqual(sum(Decimal(c["monto_total"]) for c in plan["cuotas"]), Decimal("4.40"))
        with self.assertRaises(ConflictoVenta):
            self.ventas.crear_plan_pago(CrearPlanPagoDTO(
                venta_id=venta["id_venta"], frecuencia="semanal", numero_cuotas=1,
                fecha_primera_cuota=inicio,
            ), self.admin.pk)

    def test_abono_se_aplica_a_cuotas_y_actualiza_estado(self):
        venta = self.ventas.confirmar_rapida(self.venta_dto(
            "credito-cuotas", condicion="credito", frecuencia="quincenal", numero_cuotas=2,
        ), self.admin.pk)
        self.ventas.registrar_pago(RegistrarPagoDTO(
            cliente_id=self.cliente.pk, tipo="abono", clave_idempotencia="abono-cuota",
            medios=[MedioPagoDTO("qr", Decimal("2.00"), Decimal("2.00"))],
        ), self.admin.pk)
        plan = self.ventas.obtener_plan_pago(venta["id_venta"])
        self.assertEqual(plan["cuotas"][0]["estado"], "pagada")
        self.assertEqual(plan["cuotas"][1]["estado"], "pendiente")

    def test_abono_puede_dirigirse_a_una_cuota_especifica(self):
        venta = self.ventas.confirmar_rapida(self.venta_dto(
            "credito-cuota-elegida", condicion="credito", numero_cuotas=2,
        ), self.admin.pk)
        plan = venta["plan_pago"]
        segunda = plan["cuotas"][1]
        pago = self.ventas.registrar_pago(RegistrarPagoDTO(
            cliente_id=self.cliente.pk, tipo="abono", clave_idempotencia="abono-cuota-especifica",
            medios=[MedioPagoDTO("efectivo", Decimal(segunda["saldo"]), Decimal("10.00"))],
            aplicaciones=[AplicacionPagoDTO(venta["id_venta"], Decimal(segunda["saldo"]), segunda["id_cuota"])],
        ), self.admin.pk)
        actualizado = self.ventas.obtener_plan_pago(venta["id_venta"])
        self.assertEqual(actualizado["cuotas"][0]["estado"], "pendiente")
        self.assertEqual(actualizado["cuotas"][1]["estado"], "pagada")
        self.assertEqual(pago["cuotas"][0]["cuota_id"], segunda["id_cuota"])
        distribucion = ModeloAplicacionCuota.objects.select_related(
            "aplicacion__pago", "aplicacion__venta", "cuota__plan",
        ).get(cuota_id=segunda["id_cuota"])
        self.assertEqual(distribucion.aplicacion.pago_id, pago["id_pago"])
        self.assertEqual(distribucion.aplicacion.venta_id, venta["id_venta"])
        self.assertEqual(distribucion.cuota.plan.venta_id, distribucion.aplicacion.venta_id)

    def test_no_permite_aplicar_una_venta_a_la_cuota_de_otra(self):
        primera = self.ventas.confirmar_rapida(self.venta_dto(
            "credito-cuota-venta-1", condicion="credito", numero_cuotas=2,
        ), self.admin.pk)
        segunda = self.ventas.confirmar_rapida(self.venta_dto(
            "credito-cuota-venta-2", condicion="credito", numero_cuotas=2,
        ), self.admin.pk)
        cuota_ajena = segunda["plan_pago"]["cuotas"][0]

        with self.assertRaisesMessage(ReglaVenta, "La cuota seleccionada no pertenece"):
            self.ventas.registrar_pago(RegistrarPagoDTO(
                cliente_id=self.cliente.pk,
                tipo="abono",
                clave_idempotencia="abono-cuota-venta-ajena",
                medios=[MedioPagoDTO("qr", Decimal("2.00"), Decimal("2.00"))],
                aplicaciones=[AplicacionPagoDTO(
                    primera["id_venta"], Decimal("2.00"), cuota_ajena["id_cuota"],
                )],
            ), self.admin.pk)
        self.assertFalse(ModeloAplicacionCuota.objects.filter(
            cuota_id=cuota_ajena["id_cuota"],
        ).exists())

    def test_anular_abono_restaura_saldo_sin_borrarlo(self):
        self.ventas = VentasService(
            self.repo_ventas, IntegracionesPedidosDjango(),
            InventarioService(RepositorioInventario(), self.servicio.repo),
            UnitOfWorkVentasDjango(), RelojDjango(),
            auditoria=RegistradorAuditoriaDual(),
        )
        venta = self.ventas.confirmar_rapida(self.venta_dto("credito-anulacion", condicion="credito"), self.admin.pk)
        pago = self.ventas.registrar_pago(RegistrarPagoDTO(
            cliente_id=self.cliente.pk, tipo="abono", clave_idempotencia="abono-anulable",
            medios=[MedioPagoDTO("qr", Decimal("2.00"), Decimal("2.00"))],
        ), self.admin.pk)
        self.ventas.anular_pago(pago["id_pago"], "Referencia registrada por error", self.admin.pk)
        self.assertEqual(self.repo_ventas.obtener_pago(pago["id_pago"])["estado"], "anulado")
        self.assertEqual(self.ventas.detalle(venta["id_venta"])["saldo"], "4.00")
        evento = ModeloAuditoriaAcceso.objects.get(
            tipo_evento="COBRO_ANULADO", objeto_id=str(pago["id_pago"]),
        )
        self.assertEqual(evento.id_usuario_id, self.admin.pk)
        self.assertEqual(evento.motivo, "Referencia registrada por error")

    def test_encargado_consulta_ventas_pero_no_opciones_financieras_de_creacion(self):
        listado = self.client.get("/api/sales/ventas/", **self.auth(self.encargado))
        opciones = self.client.get("/api/sales/ventas/opciones/", **self.auth(self.encargado))
        pedidos = self.client.get("/api/sales/pedidos/", **self.auth(self.encargado))
        opciones_pedido = self.client.get("/api/sales/pedidos/opciones/", **self.auth(self.encargado))
        crear_pedido = self.client.post(
            "/api/sales/pedidos/crear-y-reservar/", {}, format="json",
            **self.auth(self.encargado),
        )
        self.assertEqual(listado.status_code, 200)
        self.assertEqual(opciones.status_code, 403)
        self.assertEqual(pedidos.status_code, 200)
        self.assertEqual(opciones_pedido.status_code, 403)
        self.assertEqual(crear_pedido.status_code, 403)

    def test_solo_administrador_puede_crear_plan_por_api(self):
        venta = self.ventas.confirmar_rapida(self.venta_dto("credito-plan-api", condicion="credito"), self.admin.pk)
        plan = ModeloPlanPago.objects.get(venta_id=venta["id_venta"])
        ModeloCuotaPlanPago.objects.filter(plan=plan).delete()
        plan.delete()
        datos = {"frecuencia": "semanal", "numero_cuotas": 2, "fecha_primera_cuota": str(timezone.localdate() + timedelta(days=1)), "tasa_interes_mensual": "0.00"}
        url = f"/api/sales/ventas/{venta['id_venta']}/plan-pago/"
        self.assertEqual(self.client.post(url, datos, format="json", **self.auth(self.encargado)).status_code, 403)
        self.assertEqual(self.client.post(url, datos, format="json", **self.auth(self.admin)).status_code, 201)
