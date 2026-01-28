from odoo import fields, models, api, _
from odoo.exceptions import UserError
from odoo.tools import html2plaintext
import zeep
import zeep.transports
from zeep.plugins import HistoryPlugin
from requests import Session
import lxml.etree as etree
import requests
import logging

_logger = logging.getLogger(__name__)

CAEX_SESSION = Session()
CAEX_SESSION.verify = False

class DeliverCarrierCaex(models.Model):
    _inherit = 'delivery.carrier'

    # 1. Añadimos "caex" como un nuevo tipo de proveedor
    delivery_type = fields.Selection(
        selection_add=[('caex', 'CAEX Logistics')],
        ondelete={'caex': 'set default'}
    )

    caex_test_wsdl_url = fields.Char(
        string='URL WSDL (Pruebas)',
        default='http://wsqa.caexlogistics.com:1880/wsCAEXLogisticsSB/wsCAEXLogisticsSB.asmx?WSDL'
    )
    caex_prod_wsdl_url = fields.Char(
        string='URL WSDL (Producción)',
        default='https://ws.caexlogistics.com/wsCAEXLogisticsSB/wsCAEXLogisticsSB.asmx?WSDL'
    )
    
    caex_codigo_credito = fields.Char(
        string="Código de Crédito",
        help="Código de crédito proporcionado por CAEX."
    )
    caex_login = fields.Char(string='Login (Usuario)')
    caex_password = fields.Char(string='Password')
    caex_poblado_origen_id = fields.Many2one(
        'delivery.caex.poblados',
        string="Poblado de Origen (Bodega)",
        help="El código de poblado desde donde se envían los paquetes."
    )
    caex_tipo_servicio = fields.Selection(
        [('1', 'Estándar'),
         ('2', 'Collect'),
         ('3', 'COD'),
         ('4', 'Especial'),
         ('5', 'Comprobante de entrega')],
        string="Tipo de Servicio",
        default='1'
    )
    caex_formato_impresion = fields.Selection(
        [('1', 'Sticker 4"x4"'),
         ('2', 'Carta'),
         ('3', 'Sticker 4"x6"'),
         ('4', 'Sticker 4”x6” (Guía de remisión HN)')],
        string="Formato de Etiqueta",
        default='1'
    )
    
    caex_tipo_pieza_default = fields.Many2one(
        "delivery.caex.tipos_piezas",
        string="Tipo de Pieza (Defecto)",
        help="El código de pieza por defecto (ej. 'CAJA' o 'SOBRE') del catálogo de CAEX."
    )

    def _get_caex_client_and_auth(self):
        self.ensure_one()

        wsdl_url = self.caex_test_wsdl_url
        if self.prod_environment:
            wsdl_url = self.caex_prod_wsdl_url
            
        if not wsdl_url:
            raise UserError(_("Por favor, provea una URL para el entorno seleccionado (Pruebas o Producción)."))
            
        if not all([self.caex_login, self.caex_password]):
            raise UserError(_("Faltan credenciales de CAEX (Login o Password) en la configuración del método de entrega."))

        try:
            global CAEX_SESSION
            
            plugins = []
            history = None
            if not self.prod_environment:
                history = HistoryPlugin()
                plugins.append(history)
                
            requests.packages.urllib3.disable_warnings(requests.packages.urllib3.exceptions.InsecureRequestWarning)
            transport = zeep.transports.Transport(session=CAEX_SESSION)
            
            client = zeep.Client(
                wsdl=wsdl_url, 
                transport=transport, 
                plugins=plugins
            )
            
            auth_type = client.get_type('ns0:ItemAutenticacion')
            auth_data = auth_type(Login=self.caex_login, Password=self.caex_password)
            
            return client, auth_data, history

        except Exception as e:
            raise UserError(_("No se pudo conectar al WSDL de CAEX.\nError: %s") % e)

    def caex_sync_departamentos(self):
        """Llama a la API ObtenerListadoDepartamentos."""
        _logger.info("Iniciando sincronización de Departamentos CAEX...")
        self.ensure_one()
        client, auth_data, history = self._get_caex_client_and_auth()
        
        try:
            response = client.service.ObtenerListadoDepartamentos(Autenticacion=auth_data)
        except Exception as e:
            raise UserError(_("Error al llamar a ObtenerListadoDepartamentos:\n%s") % e)

        if not response.ResultadoOperacion.ResultadoExitoso:
            raise UserError(_("La API de CAEX devolvió un error (Departamentos):\n%s") % response.ResultadoOperacion.MensajeError)

        if not response.ListadoDepartamentos:
            return 0, 0 # No hay nada que sincronizar

        departamentos_list = response.ListadoDepartamentos.Departamento
        mun_model = self.env['delivery.caex.departamentos']
        c, u = 0, 0

        for dep in departamentos_list:
            vals = {
                'codigo': dep.Codigo,
                'nombre': dep.Nombre,
            }
            existing = mun_model.search([('codigo', '=', dep.Codigo)], limit=1)
            if existing:
                existing.write(vals)
                u += 1
            else:
                mun_model.create(vals)
                c += 1
        
        _logger.info(f"Departamentos CAEX: {c} creados, {u} actualizados.")
        return c, u

    def caex_sync_municipios(self):
        """Llama a la API ObtenerListadoMunicipios."""
        _logger.info("Iniciando sincronización de Municipios CAEX...")
        self.ensure_one()
        client, auth_data, history = self._get_caex_client_and_auth()
        
        try:
            response = client.service.ObtenerListadoMunicipios(Autenticacion=auth_data)
        except Exception as e:
            raise UserError(_("Error al llamar a ObtenerListadoMunicipios:\n%s") % e)

        if not response.ResultadoOperacion.ResultadoExitoso:
            raise UserError(_("La API de CAEX devolvió un error (Municipios):\n%s") % response.ResultadoOperacion.MensajeError)

        if not response.ListadoMunicipios:
            return 0, 0 # No hay nada que sincronizar

        municipios_list = response.ListadoMunicipios.Municipio
        mun_model = self.env['delivery.caex.municipios']
        dep_model = self.env['delivery.caex.departamentos']
        c, u = 0, 0

        for mun in municipios_list:
            departamento = dep_model.search([('codigo', '=', mun.CodigoDepto)], limit=1)
            vals = {
                'codigo': mun.Codigo,
                'nombre': mun.Nombre,
                'codigo_depto': mun.CodigoDepto,
                'codigo_cabecera': mun.CodigoCabecera,
                'departamento_id': departamento.id if departamento else False,
            }
            existing = mun_model.search([
                ('codigo', '=', mun.Codigo),
                ('codigo_depto', '=', mun.CodigoDepto)
            ], limit=1)
            
            if existing:
                existing.write(vals)
                u += 1
            else:
                mun_model.create(vals)
                c += 1
        
        _logger.info(f"Municipios CAEX: {c} creados, {u} actualizados.")
        return c, u

    def caex_sync_poblados(self):
        """Llama a la API ObtenerListadoPoblados."""
        _logger.info("Iniciando sincronización de Poblados CAEX...")
        self.ensure_one()
        client, auth_data, history = self._get_caex_client_and_auth()
        
        try:
            response = client.service.ObtenerListadoPoblados(Autenticacion=auth_data)
        except Exception as e:
            raise UserError(_("Error al llamar a ObtenerListadoPoblados:\n%s") % e)

        if not response.ResultadoOperacion.ResultadoExitoso:
            raise UserError(_("La API de CAEX devolvió un error (Poblados):\n%s") % response.ResultadoOperacion.MensajeError)

        if not response.ListadoPoblados:
            return 0, 0

        poblados_list = response.ListadoPoblados.Poblado
        pob_model = self.env['delivery.caex.poblados']
        mun_model = self.env['delivery.caex.municipios']
        c, u = 0, 0

        for pob in poblados_list:
            municipio = mun_model.search([
                ('codigo', '=', pob.CodigoMunicipio),
                ('codigo_depto', '=', pob.CodigoDepto)
            ], limit=1)

            vals = {
                'codigo': pob.Codigo,
                'nombre': pob.Nombre,
                'codigo_depto': pob.CodigoDepto,
                'codigo_municipio': pob.CodigoMunicipio,
                'zona_roja': pob.ZonaRoja,
                'municipio_id': municipio.id if municipio else False,
            }
            existing = pob_model.search([('codigo', '=', pob.Codigo)], limit=1)
            if existing:
                existing.write(vals)
                u += 1
            else:
                pob_model.create(vals)
                c += 1
        
        _logger.info(f"Poblados CAEX: {c} creados, {u} actualizados.")
        return c, u

    def caex_sync_tipos_piezas(self):
        """Llama a la API ObtenerTiposPiezas."""
        _logger.info("Iniciando sincronización de Tipos de Pieza CAEX...")
        self.ensure_one()
        client, auth_data, history = self._get_caex_client_and_auth()
        
        try:
            response = client.service.ObtenerTiposPiezas(Autenticacion=auth_data)
        except Exception as e:
            raise UserError(_("Error al llamar a ObtenerTiposPiezas:\n%s") % e)

        if not response.ResultadoOperacion.ResultadoExitoso:
            raise UserError(_("La API de CAEX devolvió un error (Tipos Piezas):\n%s") % response.ResultadoOperacion.MensajeError)

        if not response.ListadoPiezas:
            return 0, 0

        piezas_list = response.ListadoPiezas.Pieza
        pieza_model = self.env['delivery.caex.tipos_piezas']
        c, u = 0, 0

        for pieza in piezas_list:
            vals = {
                'codigo': pieza.Codigo,
                'descripcion': pieza.Descripcion,
            }
            existing = pieza_model.search([('codigo', '=', pieza.Codigo)], limit=1)
            if existing:
                existing.write(vals)
                u += 1
            else:
                pieza_model.create(vals)
                c += 1
        
        _logger.info(f"Tipos de Pieza CAEX: {c} creados, {u} actualizados.")
        return c, u
    
    def caex_sync_data(self):
        """
        Función Maestra: Llama a todos los métodos de sincronización
        y devuelve una sola notificación (con detalles en el log).
        """
        _logger.info("Iniciando sincronización maestra de CAEX...")
        self.ensure_one()
        try:
            c, u = self.caex_sync_departamentos()
            _logger.info(f"Departamentos: {c} creados, {u} actualizados.")
            
            c, u = self.caex_sync_municipios()
            _logger.info(f"Municipios: {c} creados, {u} actualizados.")
            
            c, u = self.caex_sync_poblados()
            _logger.info(f"Poblados: {c} creados, {u} actualizados.")
            
            c, u = self.caex_sync_tipos_piezas()
            _logger.info(f"Tipos de Pieza: {c} creados, {u} actualizados.")

        except Exception as e:
            raise UserError(_("Falló la sincronización de CAEX: %s") % str(e))
        
        # Devolver una sola notificación simple
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Sincronización Completa"),
                'message': _("Todos los catálogos de CAEX han sido actualizados. R:evise el log para detalles."),
                'type': 'success',
            }
        }

    # Nos conectamos a la API SOAP de CAEX para enviar guías

    def caex_send_shipping(self, pickings):
        """
        Función principal que Odoo llama para ENVIAR la guía.
        Implementa el método GenerarGuia de la API SOAP.
        """
        _logger.info("Iniciando 'caex_send_shipping'...")
        res = []
        
        try:
            # Obtenemos el cliente, auth, Y el historial (history)
            client, auth_data, history = self._get_caex_client_and_auth()

            # Obtener los "Tipos" (constructores) de Zeep
            recoleccion_type = client.get_type('ns0:DatosRecoleccion')
            piezas_array_type = client.get_type('ns0:ArrayOfItemRecoleccionItem')
            pieza_type = client.get_type('ns0:ItemRecoleccionItem')
            recoleccion_array_type = client.get_type('ns0:ArrayOfDatosRecoleccion')

        except Exception as e:
            raise UserError(_("Error al inicializar la conexión con CAEX:\n%s") % e)
        
        lista_recolecciones = [] 

        for picking in pickings:
            # Validaciones de datos
            if not picking.caex_poblado_destino_id:
                raise UserError(_("Por favor, seleccione un 'Poblado Destino (CAEX)' en el albarán %s.") % picking.name)
            if not self.caex_poblado_origen_id:
                raise UserError(_("Por favor, configure el 'Poblado de Origen' en el método de entrega."))
            if not self.caex_tipo_pieza_default:
                raise UserError(_("Por favor, configure el 'Tipo de Pieza (Defecto)' en el método de entrega."))
            
            # Construir la lista de Piezas 
            piezas_list = []
            piece_counter = 1
            
            for line in picking.move_line_ids.filtered(lambda l: l.qty_done > 0):
                sale_line = line.move_id.sale_line_id
                weight_line = (line.product_id.weight * line.qty_done) or 1.0
                if self.caex_tipo_servicio == '3':  # COD
                    cod_line = sale_line.price_total / line.qty_done
                else:
                    cod_line = 0.0
                
                pieza_data = pieza_type(
                    NumeroPieza=piece_counter, 
                    TipoPieza=self.caex_tipo_pieza_default.codigo, 
                    PesoPieza=weight_line, 
                    MontoCOD=cod_line
                )
                piezas_list.append(pieza_data)
                piece_counter += 1

            if not piezas_list:
                raise UserError(_("El albarán %s no tiene líneas con cantidad 'Hecha' > 0.") % picking.name)
            
            piezas_array = piezas_array_type(Pieza=piezas_list)
            
            # Construir el objeto principal de envío
            sender = picking.picking_type_id.warehouse_id.partner_id
            customer = picking.partner_id

            # --- CAMBIO AQUÍ: Definir parámetros en un diccionario ---
            recoleccion_params = {
                'RecoleccionID': picking.name,
                'RemitenteNombre': sender.name or picking.company_id.name,
                'RemitenteDireccion': sender.street or 'N/A',
                'RemitenteTelefono': sender.phone or 'N/A',
                'DestinatarioNombre': customer.name,
                'DestinatarioDireccion': customer.street or 'N/A',
                'DestinatarioTelefono': customer.phone or 'N/A',
                'DestinatarioContacto': customer.name,
                'DestinatarioNIT': customer.vat or 'C/F',
                'ReferenciaCliente1': picking.origin or picking.name , # agregar total de la orden
                'ReferenciaCliente2': picking.note and html2plaintext(picking.note)[:50] or '',
                'CodigoPobladoDestino': picking.caex_poblado_destino_id.codigo,
                'CodigoPobladoOrigen': self.caex_poblado_origen_id.codigo,
                'TipoServicio': self.caex_tipo_servicio,
                'FormatoImpresion': self.caex_formato_impresion,
                'CodigoCredito': self.caex_codigo_credito,
                'MontoAsegurado': picking.caex_insurance_value or 0.0,
                'Observaciones': html2plaintext(picking.note) or '',
                'CodigoReferencia': picking.id,
                'TokenDireccion': '',
                'Piezas': piezas_array
            }

            if picking.carrier_id.caex_tipo_servicio == '3':
                recoleccion_params.update({
                    'MontoCOD': picking.sale_id.amount_total,
                })
            else:
                recoleccion_params.update({
                    'MontoCOD': 0.0,
                })
                    
            if picking.caex_tipo_entrega:
                recoleccion_params.update({
                    'FechaRecoleccion': picking.scheduled_date.strftime('%Y-%m-%dT%H:%M:%S'),
                    'TipoEntrega': 1
                })

            # Instanciar el objeto usando el desempaquetado de diccionario (**)
            recoleccion_data = recoleccion_type(**recoleccion_params)
            # ---------------------------------------------------------

            lista_recolecciones.append(recoleccion_data)

        try:
            recoleccion_array_final = recoleccion_array_type(DatosRecoleccion=lista_recolecciones)
            
            # EJECUCIÓN DE LA LLAMADA
            response = client.service.GenerarGuia(
                Autenticacion=auth_data, 
                ListaRecolecciones=recoleccion_array_final
            )
        except Exception as e:
            raise UserError(_("Error al llamar al servicio GenerarGuia:\n%s") % e)

        ## Validar que los campos esten llenos( dept mun y poblado)

        # PROCESAR RESPUESTA
        if not response or not response.ResultadoOperacionMultiple:
            raise UserError(_("Respuesta inválida de la API de CAEX."))
        
        if not response.ResultadoOperacionMultiple.ResultadoExitoso:
            raise UserError(_("Error de API CAEX:\n%s") % response.ResultadoOperacionMultiple.MensajeError)
            
        results_dict = {r.RecoleccionID: r for r in response.ListaRecolecciones.DatosRecoleccion} if response.ListaRecolecciones else {}

        for picking in pickings:
            result_data = results_dict.get(picking.name)
            
            if not result_data or not result_data.ResultadoOperacion.ResultadoExitoso:
                error = result_data.ResultadoOperacion.MensajeError if result_data else "Sin respuesta."
                raise UserError(_("Error en guía para %s:\n%s") % (picking.name, error))
                
            res.append({
                'exact_price': result_data.MontoTarifa,
                'tracking_number': result_data.NumeroGuia
            })
            
            picking.write({
                'caex_tracking_url': result_data.URLConsulta,
                'caex_label_url': result_data.URLRecoleccion
            })
            
            cost_str = "Q{:.2f}".format(result_data.MontoTarifa or 0.0)
            body_html = _(
                "<b>¡Guía CAEX generada!</b><br/>"
                "Nro: %s | Costo: %s<br/>"
                "<a href='%s' target='_blank'>Ver Rastreo</a> | "
                "<a href='%s' target='_blank'>Etiqueta</a>"
            ) % (result_data.NumeroGuia, cost_str, result_data.URLConsulta, result_data.URLRecoleccion)
            
            picking.message_post(body=body_html, body_is_html=True)
            
        return res

    def caex_cancel_shipment(self, pickings):
        """
        Función principal que Odoo llama para CANCELAR la guía.
        Se integra con el método AnularGuia_Def.
        ¡CORREGIDO para leer la respuesta 'ResultadoAnulacion' directamente!
        """
        _logger.info(f"Iniciando 'caex_cancel_shipment' para {len(pickings)} albaranes.")
        
        try:
            client, auth_data, history = self._get_caex_client_and_auth()
        except Exception as e:
            raise UserError(_("Error al inicializar el cliente CAEX: %s") % e)

        codigo_credito = self.caex_codigo_credito
        if not codigo_credito:
            raise UserError(_("Falta el 'Código de Crédito' en la configuración del método de entrega CAEX."))

        for picking in pickings:
            tracking_ref = picking.carrier_tracking_ref
            if not tracking_ref:
                _logger.warning(f"Se intentó cancelar el albarán {picking.name} pero no tiene nro. de guía.")
                continue

            try:
                _logger.info(f"Llamando a client.service.AnularGuia_Def para la guía: {tracking_ref}")
                
                response = client.service.AnularGuia_Def(
                    Autenticacion=auth_data,
                    NumeroGuia=tracking_ref,
                    CodigoCredito=codigo_credito
                )
                
                if not response:
                     raise UserError(_("Respuesta inválida de la API de CAEX (AnularGuia_Def)."))
                
                if response.Resultado: 
                    _logger.info(f"Guía {tracking_ref} cancelada exitosamente.")
                    picking.message_post(body=_(
                        "Guía <b>CANCELADA</b> exitosamente en CAEX.<br/>"
                        "Nro. Guía: %s<br/>Mensaje: %s") % 
                        (tracking_ref, response.Mensaje) 
                    )
                else:
                    raise UserError(_("La API de CAEX devolvió un error al cancelar la guía %s:\n%s") % 
                        (tracking_ref, response.Mensaje) 
                    )
            
            except Exception as e:
                raise UserError(_("Error al llamar al servicio SOAP AnularGuia_Def:\n%s") % e)

        return True

    def _caex_get_tracking_data(self, picking):
        self.ensure_one()
        tracking_ref = picking.carrier_tracking_ref
        tracking_wsdl = "https://tracking.caexlogistics.com/wsCAEXLogisticsSB/wsCAEXLogisticsSB.asmx?WSDL"
        history = HistoryPlugin() 
        
        try:
            requests.packages.urllib3.disable_warnings(requests.packages.urllib3.exceptions.InsecureRequestWarning)
            transport = zeep.transports.Transport(session=CAEX_SESSION)
            client = zeep.Client(wsdl=tracking_wsdl, transport=transport, plugins=[history])
            
            request_data = {
                'Autenticacion': {
                    'Login': str(self.caex_login or ''),
                    'Password': str(self.caex_password or '')
                },
                'NumeroGuia': str(tracking_ref)
            }

            _logger.info("CAEX Tracking: Consultando guía %s", tracking_ref)
            
            response = client.service.ObtenerTrackingGuia(**request_data)

            if not response or not hasattr(response, 'ResultadoOperacion'):
                return False

            if not response.ResultadoOperacion.ResultadoExitoso:
                _logger.warning("CAEX API Error: %s", response.ResultadoOperacion.MensajeError)
                return False
                
            return response.DatosGuia

        except Exception as e:
            
            if history.last_sent is not None:
                sent_xml = etree.tostring(history.last_sent['envelope'], encoding='unicode', pretty_print=True)
                _logger.error(f"XML ENVIADO A CAEX:\n{sent_xml}")
            
            if history.last_received is not None:
                recv_xml = etree.tostring(history.last_received['envelope'], encoding='unicode', pretty_print=True)
                _logger.error(f"XML RECIBIDO DE CAEX:\n{recv_xml}")
                
            _logger.error(f"Error de conexión CAEX Tracking: {str(e)}")
            return False
        
    @api.model
    def caex_run_tracking_update(self):
        _logger.info("Iniciando cron job de rastreo CAEX...")
        
        # Mapeo de códigos según documentación
        CAEX_STATES_MAP = {
            'SR': 'Sin Recolectar',
            'R': 'Recolectado',
            'BD': 'Almacenado en bodega',
            'A': 'Entregado',
            'AA': 'Entregado - Liquidado',
            'D': 'Devolución',
            'DD': 'Devolución Entregado',
            'NM': 'Anomalía',
            'RB': 'Ruta hacia bodega destino',
        }

        caex_carriers = self.env['delivery.carrier'].search([('delivery_type', '=', 'caex')])
        
        for carrier in caex_carriers:
            pickings = self.env['stock.picking'].search([
                ('carrier_id', '=', carrier.id),
                ('carrier_tracking_ref', '!=', False),
                ('state', '=', 'done'),
                ('caex_tracking_status', 'not in', ['Entregado', 'Entregado - Liquidado'])
            ])

            for picking in pickings:
                # Obtenemos el nodo DatosGuia
                datos_guia = carrier._caex_get_tracking_data(picking)
                
                if datos_guia and hasattr(datos_guia, 'PODStatus'):
                    # Extraemos el código PODStatus
                    code = datos_guia.PODStatus
                    new_status_name = CAEX_STATES_MAP.get(code, code)
                    
                    # Actualizamos si hay cambios
                    if picking.caex_tracking_status != new_status_name:
                        picking.write({'caex_tracking_status': new_status_name})
        
        _logger.info("Cron job de rastreo CAEX finalizado.")