{
    'name': 'Saturday Operations',
    'version': '19.0.0.1.0',
    'summary': 'Minimal operations interface for native Odoo business records',
    'depends': ['stock', 'sale_stock', 'purchase_stock', 'mrp', 'hr_attendance', 'account'],
    'data': [
        'views/production.xml',
        'security/purchasing.xml',
        'security/purchasing/ir.model.access.csv',
        'views/purchasing.xml',
        'security/employees_rules.xml',
        'security/employees/ir.model.access.csv',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
