from pathlib import Path

from odoo import http
from odoo.http import request
from werkzeug.exceptions import Forbidden, NotFound

from odoo.addons.saturday_ops.controllers.operations import json_response

APP = Path(__file__).resolve().parent / 'static' / 'app'


def require_access():
    if 'sat.extension.navigation' not in request.env or not hasattr(
            request.env['sat.extension.navigation'], '_reference_allowed'):
        raise NotFound()
    if not request.env['sat.extension.navigation']._reference_allowed():
        raise Forbidden('Reference report access is required.')


class ReferenceExtension(http.Controller):
    @http.route('/sat/extensions/reference', type='http', auth='user', methods=['GET'])
    def page(self):
        require_access()
        file = APP / 'index.html'
        if not file.is_file():
            raise NotFound()
        return request.make_response(file.read_text(encoding='utf-8'), headers=[
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store')])

    @http.route('/sat/api/extensions/reference', type='http', auth='user', methods=['GET'])
    def report(self):
        require_access()
        rows = request.env['res.partner'].search_read([
            ('company_id', '=', request.env.company.id), ('sat_reference_label', '!=', False),
        ], ['name', 'sat_reference_label'], limit=100, order='id')
        return json_response({'rows': rows})
