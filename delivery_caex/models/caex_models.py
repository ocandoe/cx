from odoo import models, fields, api, _

class CaexDepartamentos(models.Model):
    _name = 'delivery.caex.departamentos'
    _description = 'Departamentos de CAEX Logistics'
    _rec_name = 'nombre'
    _order = 'nombre'

    codigo = fields.Char(string="Código", index=True, readonly=True)
    nombre = fields.Char(string="Nombre", readonly=True)
        
    _sql_constraints = [
        ('codigo_uniq', 'unique(codigo)', 'El Código del departamento debe ser único.')
    ]

class CaexMunicipios(models.Model):
    _name = 'delivery.caex.municipios'
    _description = 'Municipios de CAEX Logistics'
    _rec_name = 'nombre'
    _order = 'nombre'
    
    codigo = fields.Char(string="Código", index=True, readonly=True)
    nombre = fields.Char(string="Nombre", readonly=True)
    codigo_cabecera = fields.Char(string="Código Cabecera", readonly=True)
    codigo_depto = fields.Char(string="Código Depto", readonly=True)
    
    departamento_id = fields.Many2one(
        'delivery.caex.departamentos', 
        string="Departamento", 
    )

    _sql_constraints = [
        ('codigo_mun_uniq', 'unique(codigo, codigo_depto)', 'El Código y el Departamento del municipio deben ser únicos.')
    ]

class CaexPoblados(models.Model):
    _name = 'delivery.caex.poblados'
    _description = 'Poblados de CAEX Logistics'
    _rec_name = 'nombre'
    _order = 'nombre'
    
    codigo = fields.Char(string="Código", index=True, readonly=True)
    nombre = fields.Char(string="Nombre", readonly=True)
    codigo_depto = fields.Char(string="CodigoDepto", readonly=True)
    codigo_municipio = fields.Char(string="CodigoMunicipio", readonly=True)
    zona_roja = fields.Integer(string="Zona Roja", readonly=True)
    
    municipio_id = fields.Many2one(
        'delivery.caex.municipios', 
        string="Municipio",
    )

    _sql_constraints = [
        ('codigo_pob_uniq', 'unique(codigo)', 'El Código del poblado debe ser único.')
    ]

class CaexTiposPiezas(models.Model):
    _name = 'delivery.caex.tipos_piezas'
    _description = 'Tipos de Pieza de CAEX Logistics'
    _rec_name = 'descripcion'
    _order = 'descripcion'

    codigo = fields.Char(string="Código", index=True, readonly=True)
    descripcion = fields.Char(string="Descripción", readonly=True)

    _sql_constraints = [
        ('codigo_pieza_uniq', 'unique(codigo)', 'El Código de la pieza debe ser único.')
    ]