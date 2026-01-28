from odoo import models, fields, api, _

class StockPickingCaex(models.Model):
    _inherit = 'stock.picking'

    # Campo relacionado para mostrar/ocultar campos
    carrier_delivery_type = fields.Selection(
        related='carrier_id.delivery_type',
        readonly=True
    )
    
    # Campo de selección para el destino
    caex_departamento_destino_id = fields.Many2one(
        'delivery.caex.departamentos', 
        string="Departamento Destino (CAEX)",
        help="Departamento de destino según el catálogo de CAEX."
    )
    caex_municipio_destino_id = fields.Many2one(
        'delivery.caex.municipios', 
        string="Municipio Destino (CAEX)",
        help="Municipio de destino según el catálogo de CAEX."
    )
    caex_poblado_destino_id = fields.Many2one(
        'delivery.caex.poblados', 
        string="Poblado Destino (CAEX)",
        help="Poblado de destino según el catálogo de CAEX."
    )

    # Campo para guardar la URL de la etiqueta
    caex_label_url = fields.Char(
        string="URL Etiqueta CAEX",
        readonly=True,
        copy=False
    )
    caex_tracking_url = fields.Char(
        string="URL Rastreo CAEX",
        readonly=True,
        copy=False
    )
    caex_tipo_entrega = fields.Boolean("Recolecion / Entrega mismo día")
    caex_insurance_value = fields.Float("Valor Asegurado CAEX")

    caex_tracking_status = fields.Char(
        string="Estado Rastreo CAEX",
        readonly=True,
        copy=False
    )