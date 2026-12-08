from pathlib import Path

from odoo import http
from odoo.http import request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

APP = Path(__file__).resolve().parents[1] / 'static' / 'app'


def json_response(data):
    return request.make_json_response(data, headers=[('Cache-Control', 'no-store')])


def require_stock_access():
    if not request.env.user.has_group('stock.group_stock_user'):
        raise Forbidden('Inventory access is required.')


def parse_positive(value, label, default=None, maximum=2_147_483_647):
    if value is None or value == '':
        if default is not None:
            return default
        raise BadRequest(f'{label} is required.')
    try:
        number = int(value)
    except (ValueError, TypeError):
        raise BadRequest(f'Invalid {label}.')
    if number < 1 or number > maximum:
        raise BadRequest(f'Invalid {label}.')
    return number


def template_domain():
    return [('sale_ok', '=', True), ('is_storable', '=', True),
            ('company_id', 'in', [False, request.env.company.id])]


class SaturdayOperations(http.Controller):
    @http.route('/sat/', type='http', auth='user', methods=['GET'])
    def app(self, area=None, **kwargs):
        if area != 'purchasing' or not request.env.user.has_group('account.group_account_invoice'):
            require_stock_access()
        file = APP / 'index.html'
        if not file.is_file():
            raise NotFound('Frontend build missing.')
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/sat/sw.js', type='http', auth='public', methods=['GET'])
    def service_worker(self):
        file = APP / 'sw.js'
        if not file.is_file():
            raise NotFound()
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'application/javascript'), ('Cache-Control', 'no-cache')])

    @http.route('/sat/api/navigation', type='http', auth='user', methods=['GET'])
    def navigation(self):
        user = request.env.user
        if not user.has_group('base.group_user'):
            raise Forbidden('Internal user access is required.')
        stock = user.has_group('stock.group_stock_user')
        finance = user.has_group('account.group_account_invoice')
        attendance = user.has_group('hr_attendance.group_hr_attendance_user')
        hr = user.has_group('hr.group_hr_manager')
        return json_response({
            'stock': stock,
            'production': stock and user.has_group('mrp.group_mrp_user'),
            'sales': stock and finance and user.has_group('sales_team.group_sale_salesman'),
            'purchasing': stock or finance,
            'attendance': attendance, 'directory': hr, 'salary': hr,
            'attendanceHistory': attendance and hr,
        })

    @http.route('/sat/api/catalog', type='http', auth='user', methods=['GET'])
    def catalog(self):
        require_stock_access()
        env = request.env
        templates = env['product.template'].search(template_domain(), order='name,id', limit=501)
        warehouses = env['stock.warehouse'].search([('company_id', '=', env.company.id)], order='id')
        if len(templates) > 500:
            raise BadRequest('Catalogue exceeds initial 500-family limit.')
        return json_response({
            'company': env.company.name,
            'warehouses': [{'id': w.id, 'name': w.name} for w in warehouses],
            'templates': [{'id': t.id, 'name': t.name} for t in templates],
        })

    @http.route('/sat/api/attributes', type='http', auth='user', methods=['GET'])
    def attributes(self, template_id=None):
        require_stock_access()
        template = self._template(template_id)
        return json_response({'attributes': [
            {'id': line.attribute_id.id, 'name': line.attribute_id.name,
             'values': [{'id': val.id, 'name': val.name} for val in line.value_ids]}
            for line in template.attribute_line_ids
            if line.attribute_id.create_variant != 'no_variant'
        ]})

    def _template(self, template_id):
        template = request.env['product.template'].search(template_domain() + [
            ('id', '=', parse_positive(template_id, 'product family'))], limit=1)
        if not template:
            raise NotFound('Product family not found.')
        return template

    @http.route('/sat/api/stock', type='http', auth='user', methods=['GET'])
    def stock(self, template_id=None, warehouse_id=None, values='', page='1'):
        require_stock_access()
        env = request.env
        template = self._template(template_id)
        warehouse = env['stock.warehouse'].search([
            ('id', '=', parse_positive(warehouse_id, 'warehouse')),
            ('company_id', '=', env.company.id)], limit=1)
        if not warehouse:
            raise NotFound('Warehouse not found.')
        page_number = parse_positive(page, 'page', maximum=10000)
        requested_ids = set()
        if values:
            if len(values) > 400:
                raise BadRequest('Too many filters.')
            requested_ids = {parse_positive(x, 'attribute value') for x in values.split(',')}
        valid_lines = template.attribute_line_ids.filtered(lambda l: l.attribute_id.create_variant != 'no_variant')
        allowed = set(valid_lines.value_ids.ids)
        if not requested_ids <= allowed:
            raise BadRequest('Invalid filter for this product family.')
        for line in valid_lines:
            if len(requested_ids.intersection(line.value_ids.ids)) > 1:
                raise BadRequest('Select one value per attribute.')
        domain = [('product_tmpl_id', '=', template.id)]
        for value_id in sorted(requested_ids):
            domain.append(('product_template_attribute_value_ids', 'any', [
                ('product_attribute_value_id', '=', value_id)]))
        # Odoo computes on-hand and unreserved quantities in the selected saleable stock location.
        # Configure curing, scrap and quarantine outside this location subtree.
        products = env['product.product'].with_context(location=warehouse.lot_stock_id.id)
        limit = 50
        count = products.search_count(domain)
        rows = products.search(domain, order='id', offset=(page_number - 1) * limit, limit=limit)
        quantities = {r['id']: r for r in rows.read(['qty_available', 'free_qty', 'uom_id', 'default_code', 'display_name'])}
        results = []
        for product in rows:
            data = quantities[product.id]
            results.append({
                'id': product.id, 'sku': data['default_code'] or '', 'name': data['display_name'],
                'attributes': [{'id': v.attribute_id.id, 'name': v.attribute_id.name,
                                'value': v.product_attribute_value_id.name}
                               for v in product.product_template_attribute_value_ids],
                'onHand': data['qty_available'], 'available': data['free_qty'],
                'reserved': data['qty_available'] - data['free_qty'],
                'unit': data['uom_id'][1] if data['uom_id'] else '',
            })
        return json_response({'rows': results, 'count': count, 'page': page_number, 'pageSize': limit})
