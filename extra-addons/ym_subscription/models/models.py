from odoo import models, fields, api, _
from odoo.exceptions import UserError
from dateutil.relativedelta import relativedelta


class SubscriptionPlan(models.Model):
    _name = 'subscription.plan'
    _description = 'Recurring Plan'

    name = fields.Char(string="Name", required=True)
    recurrence_duration = fields.Integer(
        string="Billing Period",
        default=1,
        required=True,
    )
    recurrence_unit = fields.Selection(
        selection=[
            ('days', 'Days'),
            ('weeks', 'Weeks'),
            ('months', 'Months'),
            ('years', 'Years'),
        ],
        string="Unit",
        default='months',
        required=True,
    )
    align_to_period_start = fields.Boolean(string="Align to Period Start?")
    automatic_closing = fields.Boolean(string="Automatic Closing?")
    automatic_closing_days = fields.Integer(string="Closing Days", default=15)
    invoice_email_template_id = fields.Many2one(
        'mail.template', string="Invoice Email Template?",
        domain="[('model', '=', 'account.move')]",
    )
    closable = fields.Boolean(string="Closable?")
    pausable = fields.Boolean(string="Pausable?")
    add_products = fields.Boolean(string="Add Products?")
    renew = fields.Boolean(string="Renew?")
    optional_plan_ids = fields.Many2many(
        'subscription.plan', 'subscription_plan_optional_rel',
        'plan_id', 'optional_plan_id',
        string="Optional Plans?",
    )
    unit_price = fields.Float(string="Unit Price")
    pricing_ids = fields.One2many('subscription.plan.pricing', 'plan_id', string="Recurring Pricing")


class SubscriptionPlanPricing(models.Model):
    _name = 'subscription.plan.pricing'
    _description = 'Plan Pricing'

    plan_id = fields.Many2one('subscription.plan', string="Recurring Plan", required=True, ondelete='cascade')
    apply_to = fields.Selection([
        ('product', 'Product'),
        ('category', 'Category'),
        ('all', 'All Products'),
    ], string="Apply To?", default='all', required=True)
    product_tmpl_id = fields.Many2one('product.template', string="Product?")
    categ_id = fields.Many2one('product.category', string="Category?")
    fixed_price = fields.Float(string="Fixed Price")
    min_quantity = fields.Float(string="Min Qty?", default=0.0)
    uom_id = fields.Many2one('uom.uom', string="Units")
    validity_start = fields.Date(string="Validity Start")
    validity_end = fields.Date(string="Validity End")


class CloseReason(models.Model):
    _name = 'subscription.close.reason'
    _description = 'Close Reason'

    name = fields.Char(string="Reason", required=True)
    visible_in_portal = fields.Boolean(string="Selectable in Portal?", default=True)
    retention_message = fields.Text(string="Retention Message")
    retention_button_text = fields.Char(string="Button Text")
    retention_button_link = fields.Char(string="Button Link")


class ActivityType(models.Model):
    _name = 'subscription.activity.type'
    _description = 'Activity Type'

    name = fields.Char(string="Name", required=True)
    mail_activity_type_id = fields.Many2one('mail.activity.type', string="Odoo Activity Type")


class ActivityPlan(models.Model):
    _name = 'subscription.activity.plan'
    _description = 'Activity Plan'

    name = fields.Char(string="Name", required=True)
    mail_activity_plan_id = fields.Many2one('mail.activity.plan', string="Odoo Activity Plan")


class SubscriptionPricelist(models.Model):
    _name = 'subscription.pricelist'
    _description = 'Subscription Pricelist'

    product_tmpl_id = fields.Many2one('product.template', string="Product", required=True, ondelete='cascade')
    plan_id = fields.Many2one('subscription.plan', string="Plan", required=True)
    pricelist_id = fields.Many2one('product.pricelist', string="Pricelist")
    min_quantity = fields.Float(string="Min Quantity", default=0.0)
    packaging_uom_id = fields.Many2one('uom.uom', string="Packaging UoM")
    unit_price = fields.Float(string="Unit Price")


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _valid_field_parameter(self, field, name):
        return name == 'selection_colors' or super()._valid_field_parameter(field, name)

    recurring_plan_id = fields.Many2one(
        'subscription.plan',
        string="Recurring Plan",
    )
    recurring_until = fields.Date(string="Until")
    has_subscription_products = fields.Boolean(
        string="Has Subscription",
        compute='_compute_has_subscription_products',
        store=True,
    )
    subscription_status = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('in_progress', 'In Progress'),
            ('expired', 'Expired'),
            ('paused', 'Paused'),
            ('cancelled', 'Cancelled'),
        ],
        selection_colors={
            'draft': 'secondary',
            'in_progress': 'success',
            'expired': 'danger',
            'paused': 'warning',
            'cancelled': 'dark',
        },
        string="Subscription Status",
        compute='_compute_subscription_status',
        store=True,
    )
    parent_subscription_id = fields.Many2one(
        'sale.order', string="Parent Subscription",
    )
    first_contract_date = fields.Date(string="First Contract Date")
    recurring = fields.Boolean(
        string="Recurring",
        compute='_compute_recurring', store=True,
    )
    non_recurring = fields.Boolean(
        string="Non Recurring",
        compute='_compute_recurring', store=True,
    )
    mrr = fields.Monetary(
        string="MRR",
        compute='_compute_mrr', store=True,
        currency_field='currency_id',
    )

    @api.depends('order_line.product_id.product_tmpl_id.subscription')
    def _compute_has_subscription_products(self):
        for order in self:
            order.has_subscription_products = any(
                l.product_id.product_tmpl_id.subscription
                for l in order.order_line
            )

    @api.depends('state', 'recurring_until', 'recurring_plan_id', 'has_subscription_products')
    def _compute_subscription_status(self):
        for order in self:
            if not order.has_subscription_products or not order.recurring_plan_id:
                order.subscription_status = False
            elif order.state == 'cancel':
                order.subscription_status = 'cancelled'
            elif order.state in ('draft', 'sent'):
                order.subscription_status = 'draft'
            elif order.recurring_until and order.recurring_until < fields.Date.today():
                order.subscription_status = 'expired'
            else:
                order.subscription_status = 'in_progress'

    @api.depends('recurring_plan_id')
    def _compute_recurring(self):
        for order in self:
            is_rec = bool(order.recurring_plan_id)
            order.recurring = is_rec
            order.non_recurring = not is_rec

    @api.depends('order_line.price_subtotal', 'order_line.product_id.product_tmpl_id.subscription')
    def _compute_mrr(self):
        for order in self:
            total = 0.0
            for line in order.order_line:
                if line.product_id.product_tmpl_id.subscription:
                    total += line.price_subtotal
            order.mrr = total

    def action_confirm(self):
        for order in self:
            subscription_products = order.order_line.filtered(
                lambda l: l.product_id.product_tmpl_id.subscription
            ).mapped('product_id.name')

            if subscription_products and not order.recurring_plan_id:
                raise UserError(_(
                    "Please select a Recurring Plan before confirming this order.\n"
                    "The following product(s) require a subscription plan:\n• %s"
                ) % "\n• ".join(subscription_products))

        return super().action_confirm()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    product_subscription = fields.Boolean(related='product_id.product_tmpl_id.subscription', string="Has Subscription")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    subscription = fields.Boolean(string="Subscription")
    subscription_pricelist_ids = fields.One2many('subscription.pricelist', 'product_tmpl_id', string="Subscription Pricelist")
