# -*- coding: utf-8 -*-
# The COPYRIGHT and LICENSE files at the top level of this repository
# contains the full copyright notices and license terms.
{
    'name': 'Cargo Express Delivery',
    'version': '18.0.1.1.0',
    'author': 'Endy Ocando, CORSISA',
    'category': '',
    'license': 'AGPL-3',
    'depends': [
        'stock_delivery',
        'sale_stock',
        'l10n_gt_crs',
        'mail',
    ],
    'demo': [],
    'website': 'http://corsisa.com.gt',
    'data': [
        'security/ir.model.access.csv',
        'data/cron_jobs.xml',
        'views/delivery_carrier.xml',
        'views/stock_picking.xml',
    ],
    
    'images': [],
    'test': [],
    'installable': True,
    'auto_install': False,
}