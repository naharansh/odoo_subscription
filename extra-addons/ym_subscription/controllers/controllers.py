from odoo import _, http
from odoo.exceptions import AccessError, MissingError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class SubscriptionPortal(CustomerPortal):

    # ------------------------------------------------------------
    # My Ym-Subscription
    # ------------------------------------------------------------

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        SaleOrder = request.env['sale.order']
        if 'subscription_count' in counters:
            values['subscription_count'] = SaleOrder.search_count(
                self._prepare_subscriptions_domain(partner)
            ) if SaleOrder.has_access('read') else 0
        return values

    def _prepare_subscriptions_domain(self, partner):
        return [
            ('partner_id', 'child_of', [partner.commercial_partner_id.id]),
            ('recurring_plan_id', '!=', False),
            ('has_subscription_products', '=', True),
        ]

    def _prepare_subscriptions_rendering_values(self, page=1, **kwargs):
        SaleOrder = request.env['sale.order']
        partner = request.env.user.partner_id
        domain = self._prepare_subscriptions_domain(partner)
        url = '/my/subscriptions'
        pager_values = portal_pager(
            url=url,
            total=SaleOrder.search_count(domain) if SaleOrder.has_access('read') else 0,
            page=page,
            step=self._items_per_page,
        )
        orders = SaleOrder.search(
            domain, order='date_order desc',
            limit=self._items_per_page, offset=pager_values['offset'],
        ) if SaleOrder.has_access('read') else SaleOrder
        return {
            'subscriptions': orders.sudo(),
            'page_name': 'subscription',
            'pager': pager_values,
            'default_url': url,
        }

    @http.route(['/my/subscriptions', '/my/subscriptions/page/<int:page>'], type='http', auth='user', website=True)
    def portal_my_subscriptions(self, page=1, **kwargs):
        values = self._prepare_subscriptions_rendering_values(page=page, **kwargs)
        request.session['my_subscriptions_history'] = values['subscriptions'].ids[:100]
        return request.render('ym_subscription.portal_my_subscriptions', values)

    @http.route(['/my/subscriptions/<int:subscription_id>'], type='http', auth='public', website=True)
    def portal_subscription_page(self, subscription_id, access_token=None, **kwargs):
        try:
            subscription_sudo = self._document_check_access(
                'sale.order', subscription_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        if not subscription_sudo.recurring_plan_id:
            return request.redirect('/my/subscriptions')
        values = {
            'subscription': subscription_sudo,
            'page_name': 'subscription',
            'close_reasons': request.env['subscription.close.reason'].sudo().search(
                [('active', '=', True)]),
            'optional_plans': subscription_sudo.recurring_plan_id.optional_plan_ids.sudo(),
            'addable_products': self._get_addable_products(subscription_sudo),
        }
        return request.render('ym_subscription.portal_subscription_detail', values)

    def _get_addable_products(self, subscription_sudo):
        if not subscription_sudo.recurring_plan_id.add_products:
            return request.env['product.product']
        pricelists = request.env['subscription.pricelist'].sudo().search([
            ('plan_id', '=', subscription_sudo.recurring_plan_id.id),
        ])
        return request.env['product.product'].sudo().search([
            ('product_tmpl_id', 'in', pricelists.mapped('product_tmpl_id').ids),
            ('sale_ok', '=', True),
        ])

    def _check_subscription_access(self, subscription_id, access_token=None):
        try:
            return self._document_check_access(
                'sale.order', subscription_id, access_token=access_token)
        except (AccessError, MissingError):
            raise MissingError(_("This subscription does not exist or you do not have access to it."))

    # ------------------------------------------------------------
    # Subscription actions (self-service)
    # ------------------------------------------------------------

    @http.route('/my/subscriptions/<int:subscription_id>/renew', type='http', auth='user', methods=['POST'], website=True)
    def portal_subscription_renew(self, subscription_id, **kwargs):
        subscription = self._check_subscription_access(subscription_id)
        if subscription.recurring_plan_id.renew:
            try:
                new_order = subscription.sudo()._prepare_renewal_order()
                return request.redirect(new_order.get_portal_url())
            except Exception:
                pass
        return request.redirect('/my/subscriptions/%s' % subscription_id)

    @http.route('/my/subscriptions/<int:subscription_id>/close', type='http', auth='user', methods=['POST'], website=True)
    def portal_subscription_close(self, subscription_id, close_reason_id=None, close_reason_description=None, **kwargs):
        subscription = self._check_subscription_access(subscription_id)
        if subscription.recurring_plan_id.closable:
            reason_id = int(close_reason_id) if close_reason_id else False
            subscription.sudo().action_subscription_close_with_reason(
                close_reason_id=reason_id, description=close_reason_description or '')
        return request.redirect('/my/subscriptions/%s' % subscription_id)

    @http.route('/my/subscriptions/<int:subscription_id>/change_plan', type='http', auth='user', methods=['POST'], website=True)
    def portal_subscription_change_plan(self, subscription_id, new_plan_id=None, **kwargs):
        subscription = self._check_subscription_access(subscription_id)
        if new_plan_id:
            try:
                subscription.sudo().portal_switch_plan(int(new_plan_id))
            except Exception:
                pass
        return request.redirect('/my/subscriptions/%s' % subscription_id)

    @http.route('/my/subscriptions/<int:subscription_id>/add_product', type='http', auth='user', methods=['POST'], website=True)
    def portal_subscription_add_product(self, subscription_id, product_id=None, quantity=1.0, **kwargs):
        subscription = self._check_subscription_access(subscription_id)
        if product_id and subscription.recurring_plan_id.add_products:
            try:
                new_order = subscription.sudo().portal_prepare_add_product_order(
                    int(product_id), float(quantity))
                return request.redirect(new_order.get_portal_url())
            except Exception:
                pass
        return request.redirect('/my/subscriptions/%s' % subscription_id)

    @http.route('/my/subscriptions/<int:subscription_id>/pause', type='http', auth='user', methods=['POST'], website=True)
    def portal_subscription_pause(self, subscription_id, **kwargs):
        subscription = self._check_subscription_access(subscription_id)
        if subscription.recurring_plan_id.pausable:
            try:
                subscription.sudo().action_subscription_pause()
            except Exception:
                pass
        return request.redirect('/my/subscriptions/%s' % subscription_id)

    @http.route('/my/subscriptions/<int:subscription_id>/restart', type='http', auth='user', methods=['POST'], website=True)
    def portal_subscription_restart(self, subscription_id, **kwargs):
        subscription = self._check_subscription_access(subscription_id)
        if subscription.recurring_plan_id.pausable:
            try:
                subscription.sudo().action_subscription_restart()
            except Exception:
                pass
        return request.redirect('/my/subscriptions/%s' % subscription_id)