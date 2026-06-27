# from odoo import http


# class YmSubscription(http.Controller):
#     @http.route('/ym_subscription/ym_subscription', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/ym_subscription/ym_subscription/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('ym_subscription.listing', {
#             'root': '/ym_subscription/ym_subscription',
#             'objects': http.request.env['ym_subscription.ym_subscription'].search([]),
#         })

#     @http.route('/ym_subscription/ym_subscription/objects/<model("ym_subscription.ym_subscription"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('ym_subscription.object', {
#             'object': obj
#         })

