import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from dateutil.relativedelta import relativedelta

_logger = logging.getLogger(__name__)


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
    activity_plan_id = fields.Many2one('subscription.activity.plan', string="Activity Plan")
    automation_ids = fields.One2many('subscription.automation', 'plan_id', string="Automation Rules")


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

    @api.onchange('product_tmpl_id')
    def _onchange_product_tmpl_id(self):
        if self.product_tmpl_id:
            self.apply_to = 'product'

    @api.constrains('apply_to', 'product_tmpl_id', 'categ_id')
    def _check_apply_to(self):
        for pricing in self:
            if pricing.apply_to == 'product' and not pricing.product_tmpl_id:
                raise ValidationError(_("Please select a product for this pricing line."))
            if pricing.apply_to == 'category' and not pricing.categ_id:
                raise ValidationError(_("Please select a category for this pricing line."))


class CloseReason(models.Model):
    _name = 'subscription.close.reason'
    _description = 'Close Reason'

    name = fields.Char(string="Reason", required=True)
    active = fields.Boolean(string="Active", default=True)
    visible_in_portal = fields.Boolean(string="Selectable in Portal?", default=True)
    retention_message = fields.Text(string="Retention Message")
    retention_button_text = fields.Char(string="Button Text")
    retention_button_link = fields.Char(string="Button Link")

    def unlink(self):
        # The database constraint for close_reason_id might be stuck on RESTRICT.
        # We forcefully clear the references using raw SQL to bypass any ORM visibility
        # rules (like multi-company or archived orders) before deleting.
        if self.ids:
            self.env.cr.execute(
                "UPDATE sale_order SET close_reason_id = NULL WHERE close_reason_id IN %s",
                (tuple(self.ids),)
            )
            # Also clear wizard references just in case
            self.env.cr.execute(
                "UPDATE subscription_close_wizard SET close_reason_id = NULL WHERE close_reason_id IN %s",
                (tuple(self.ids),)
            )
        return super().unlink()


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
    trigger = fields.Selection([
        ('expiring', 'Before Expiry'),
        ('past_due', 'Overdue Invoice'),
    ], string="Trigger", required=True, default='expiring')
    days_before = fields.Integer(string="Days Before / After", default=7)
    activity_type_ids = fields.Many2many(
        'subscription.activity.type',
        'subscription_activity_plan_type_rel',
        'plan_id', 'activity_type_id',
        string="Activity Types",
    )


class SubscriptionAutomation(models.Model):
    _name = 'subscription.automation'
    _description = 'Subscription Automation Rule'

    plan_id = fields.Many2one('subscription.plan', string="Recurring Plan", ondelete='cascade')
    name = fields.Char(string="Name", required=True)
    trigger = fields.Selection([
        ('confirm', 'On Confirmation'),
        ('renew', 'Before Renewal'),
        ('expire', 'On Expiration'),
    ], string="Trigger", default='confirm', required=True)
    delay_days = fields.Integer(string="Days Before Event", default=7)
    activity_type_id = fields.Many2one('mail.activity.type', string="Activity Type", required=True)
    summary = fields.Char(string="Summary")
    note = fields.Text(string="Note")
    user_id = fields.Many2one('res.users', string="Assigned To", domain="[('share', '=', False)]")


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
    next_invoice_date = fields.Date(
        string="Next Invoice Date",
        compute='_compute_next_invoice_date', store=True,
    )
    recurring_invoice = fields.Boolean(string="Recurring Invoice", default=True)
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
    subscription_expired = fields.Boolean(string="Subscription Expired", default=False)
    subscription_closed = fields.Boolean(string="Subscription Closed", default=False)
    parent_subscription_id = fields.Many2one(
        'sale.order', string="Parent Subscription",
    )
    subscription_history_ids = fields.One2many(
        'sale.order', 'parent_subscription_id',
        string="Subscription History",
    )
    close_reason_id = fields.Many2one('subscription.close.reason', string="Close Reason", ondelete='set null')
    close_reason_description = fields.Text(string="Close Description")
    cancellation_date = fields.Date(string="Cancellation Date")
    paused_date = fields.Date(string="Paused Date")
    paused_duration = fields.Integer(string="Paused Duration (days)")
    contract_exception = fields.Boolean(string="Contract Exception", default=False)
    expiration_reminder_sent = fields.Boolean(string="Expiration Reminder Sent", default=False)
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

    @api.depends('state', 'subscription_expired', 'subscription_closed',
                 'recurring_until', 'recurring_plan_id', 'has_subscription_products', 'paused_date')
    def _compute_subscription_status(self):
        for order in self:
            if not order.has_subscription_products or not order.recurring_plan_id:
                order.subscription_status = False
            elif order.state == 'cancel' or order.subscription_closed:
                order.subscription_status = 'cancelled'
            elif order.state in ('draft', 'sent'):
                order.subscription_status = 'draft'
            elif order.paused_date:
                order.subscription_status = 'paused'
            elif order.subscription_expired:
                order.subscription_status = 'expired'
            elif order.recurring_until and order.recurring_until <= fields.Date.today():
                order.subscription_status = 'expired'
            else:
                order.subscription_status = 'in_progress'

    @api.depends('recurring_plan_id')
    def _compute_recurring(self):
        for order in self:
            is_rec = bool(order.recurring_plan_id)
            order.recurring = is_rec
            order.non_recurring = not is_rec

    @api.depends('recurring_plan_id', 'state', 'date_order')
    def _compute_next_invoice_date(self):
        for order in self:
            if not order.recurring_plan_id:
                order.next_invoice_date = False
            elif order.state in ('draft', 'sent'):
                base = order.date_order or fields.Date.today()
                dur = order.recurring_plan_id.recurrence_duration or 1
                unit = order.recurring_plan_id.recurrence_unit
                order.next_invoice_date = fields.Date.to_date(base) + relativedelta(**{unit: dur})
            elif not order.next_invoice_date:
                base = order.date_order or fields.Date.today()
                dur = order.recurring_plan_id.recurrence_duration or 1
                unit = order.recurring_plan_id.recurrence_unit
                order.next_invoice_date = fields.Date.to_date(base) + relativedelta(**{unit: dur})

    @api.depends('order_line.price_unit', 'order_line.discount', 'order_line.product_uom_qty',
                 'order_line.product_id.product_tmpl_id.subscription',
                 'recurring_plan_id.recurrence_duration', 'recurring_plan_id.recurrence_unit',
                 'pricelist_id')
    def _compute_mrr(self):
        for order in self:
            mrr = 0.0
            for line in order.order_line:
                if not line.product_id.product_tmpl_id.subscription:
                    continue
                if order.pricelist_id and order.pricelist_id.discount_policy == 'without_discount':
                    price = line.product_id.with_context(force_company=order.company_id.id).list_price
                else:
                    price = line.price_unit
                mrr += price * (1 - line.discount / 100.0) * line.product_uom_qty
            if order.recurring_plan_id and mrr:
                dur = order.recurring_plan_id.recurrence_duration or 1
                unit = order.recurring_plan_id.recurrence_unit
                ratio_map = {'days': 12.0 / 365.0, 'weeks': 0.23, 'months': 1.0, 'years': 12.0}
                mrr = mrr / (dur * ratio_map.get(unit, 1.0))
            order.mrr = mrr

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

            if order.recurring_plan_id:
                order.recurring_invoice = True

        result = super().action_confirm()
        for order in self:
            if order.recurring_plan_id:
                order._schedule_automation_activities('confirm')
            if (order.recurring_plan_id and order.recurring_until
                    and order.recurring_until <= fields.Date.today()
                    and not order.subscription_expired):
                order.action_subscription_expire()
        return result

    def _schedule_automation_activities(self, trigger):
        if not self.recurring_plan_id:
            return
        rules = self.recurring_plan_id.automation_ids.filtered(lambda r: r.trigger == trigger)
        for rule in rules:
            existing = self.activity_ids.filtered(
                lambda a: a.activity_type_id.id == rule.activity_type_id.id
                and (a.summary or '') == (rule.summary or '')
            )
            if existing:
                continue
            self.activity_schedule(
                rule.activity_type_id.id,
                summary=rule.summary or _("Subscription automation: %s") % rule.name,
                note=rule.note or '',
                user_id=rule.user_id.id or self.user_id.id or self.env.user.id,
            )

    def _cron_subscription_automation(self):
        today = fields.Date.today()
        orders = self.search([
            ('recurring_plan_id', '!=', False),
            ('subscription_status', '=', 'in_progress'),
            ('recurring_until', '!=', False),
        ])
        for order in orders:
            renew_rules = order.recurring_plan_id.automation_ids.filtered(lambda r: r.trigger == 'renew')
            if not renew_rules:
                continue
            for rule in renew_rules:
                target = order.recurring_until - relativedelta(days=rule.delay_days or 0)
                if target <= today:
                    order._schedule_automation_activities('renew')
                    break
        return True

    def _cron_recurring_create_invoice(self):
        today = fields.Date.today()
        orders = self.search([
            ('recurring_invoice', '=', True),
            ('next_invoice_date', '<=', today),
            ('state', 'in', ('sale', 'done')),
            ('recurring_plan_id', '!=', False),
        ])
        for order in orders:
            if order.contract_exception:
                continue
            subscription_lines = order.order_line.filtered(
                lambda l: l.product_id.product_tmpl_id.subscription and l.recurring_invoice
            )
            if not subscription_lines:
                continue

            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': order.partner_invoice_id.id,
                'invoice_date': today,
                'invoice_origin': order.name,
                'invoice_line_ids': [],
                'ref': order.client_order_ref or '',
            }

            for line in subscription_lines:
                invoice_line_vals = {
                    'product_id': line.product_id.id,
                    'quantity': line.product_uom_qty,
                    'price_unit': line.price_unit,
                    'discount': line.discount,
                    'product_uom_id': line.product_uom_id.id,
                    'name': line.name,
                    'tax_ids': [(6, 0, line.tax_id.ids)],
                    'analytic_distribution': line.analytic_distribution,
                    'sale_line_ids': [(4, line.id)],
                }
                invoice_vals['invoice_line_ids'].append((0, 0, invoice_line_vals))

            invoice = self.env['account.move'].create(invoice_vals)
            invoice.action_post()

            template = order.recurring_plan_id.invoice_email_template_id
            if template:
                template.send_mail(invoice.id, force_send=False)

            dur = order.recurring_plan_id.recurrence_duration or 1
            unit = order.recurring_plan_id.recurrence_unit
            next_date = today + relativedelta(**{unit: dur})
            order.next_invoice_date = next_date

            for line in subscription_lines:
                line.recurring_next_date = next_date
                line.recurring_invoice_count += 1
                if line.recurring_invoice_limit and line.recurring_invoice_count >= line.recurring_invoice_limit:
                    line.recurring_invoice = False

        return True

    def _cron_subscription_reminder(self):
        today = fields.Date.today()

        # Subscriptions needing renewal reminder (approaching recurring_until)
        expiring_soon = self.search([
            ('recurring_plan_id', '!=', False),
            ('subscription_status', '=', 'in_progress'),
            ('recurring_until', '!=', False),
            ('recurring_until', '<=', today + relativedelta(days=7)),
            ('recurring_until', '>', today),
        ])
        for order in expiring_soon:
            if not order.contract_exception:
                order.contract_exception = True
            if not order.expiration_reminder_sent and order.partner_id.email:
                try:
                    template = self.env.ref(
                        'ym_subscription.subscription_expiration_reminder_email_template')
                    template.send_mail(order.id, force_send=True)
                    order.expiration_reminder_sent = True
                    _logger.info(
                        'Subscription expiration reminder sent for order %s to %s',
                        order.name, order.partner_id.email
                    )
                except Exception as e:
                    _logger.error(
                        'Failed to send expiration reminder for order %s: %s',
                        order.name, str(e)
                    )

        # Subscriptions past due (next_invoice_date passed but no invoice generated)
        past_due = self.search([
            ('recurring_invoice', '=', True),
            ('next_invoice_date', '!=', False),
            ('next_invoice_date', '<', today),
            ('state', 'in', ('sale', 'done')),
        ])
        for order in past_due:
            order.contract_exception = True

        return True

    def _check_subscription_invoiced(self):
        if not self.invoice_ids:
            raise UserError(_(
                "You can not upsell or renew a subscription that has not been invoiced yet. "
                "Please, update directly the %s contract or invoice it first."
            ) % self.name)

    def _prepare_renewal_order(self):
        self.ensure_one()
        self._check_subscription_invoiced()
        if not self.recurring_plan_id:
            raise UserError(_("Cannot renew a subscription with no recurring plan."))
        dur = self.recurring_plan_id.recurrence_duration or 1
        unit = self.recurring_plan_id.recurrence_unit
        base = self.recurring_until or fields.Date.today()
        new_order = self.copy({
            'name': self.env['ir.sequence'].next_by_code('sale.order') or '',
            'state': 'draft',
            'date_order': fields.Date.today(),
            'parent_subscription_id': self.id,
            'recurring_until': False,
            'next_invoice_date': False,
            'subscription_status': False,
            'subscription_expired': False,
            'subscription_closed': False,
            'contract_exception': False,
            'close_reason_id': False,
            'close_reason_description': False,
            'cancellation_date': False,
            'paused_date': False,
            'paused_duration': 0,
        })
        new_order.order_line.write({
            'recurring_invoice': True,
            'recurring_next_date': False,
            'recurring_invoice_count': 0,
        })
        new_order.recurring_until = fields.Date.to_date(base) + relativedelta(**{unit: dur})
        return new_order

    def action_renew(self):
        new_order = self._prepare_renewal_order()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': new_order.id,
            'view_mode': 'form',
            'view_id': self.env.ref('sale.view_order_form').id,
        }

    def _prepare_upsell_order(self, new_plan=False, keep_lines=False):
        self.ensure_one()
        self._check_subscription_invoiced()
        vals = {
            'name': self.env['ir.sequence'].next_by_code('sale.order') or '',
            'state': 'draft',
            'date_order': fields.Date.today(),
            'parent_subscription_id': self.id,
            'recurring_until': self.recurring_until,
            'next_invoice_date': False,
            'subscription_status': False,
            'subscription_expired': False,
            'subscription_closed': False,
            'contract_exception': False,
            'close_reason_id': False,
            'close_reason_description': False,
            'cancellation_date': False,
            'paused_date': False,
            'paused_duration': 0,
        }
        if new_plan:
            vals['recurring_plan_id'] = new_plan.id
        else:
            vals['recurring_plan_id'] = self.recurring_plan_id.id
        new_order = self.copy(vals)
        if not keep_lines:
            new_order.order_line.unlink()
        return new_order

    def action_prepare_upsell_order(self):
        new_order = self._prepare_upsell_order()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': new_order.id,
            'view_mode': 'form',
            'view_id': self.env.ref('sale.view_order_form').id,
        }

    def action_subscription_expire(self):
        self.ensure_one()
        if not self.subscription_expired:
            self._schedule_automation_activities('expire')
            close_reason = self.env['subscription.close.reason'].search(
                [('name', '=', 'Subscription expired')], limit=1)
            if not close_reason:
                close_reason = self.env['subscription.close.reason'].create({
                    'name': 'Subscription expired',
                })
            self.write({
                'subscription_expired': True,
                'close_reason_id': close_reason.id,
                'close_reason_description': _("Subscription expired on %s.") % (
                    self.recurring_until or fields.Date.today()),
                'cancellation_date': fields.Date.today(),
                'expiration_reminder_sent': True,
            })

            self.message_post(
                body=_("Your subscription <b>%s</b> has expired on <b>%s</b>. "
                       "To avoid any interruption of service, please renew your subscription.")
                % (self.name, self.recurring_until or fields.Date.today()),
                subtype_xmlid='mail.mt_comment',
            )

            if self.partner_id.email:
                try:
                    template = self.env.ref(
                        'ym_subscription.subscription_expiration_reminder_email_template')
                    template.send_mail(self.id, force_send=True)
                    _logger.info(
                        'Subscription expiration reminder sent for order %s to %s',
                        self.name, self.partner_id.email
                    )
                except Exception as e:
                    _logger.error(
                        'Failed to send expiration reminder for order %s: %s',
                        self.name, str(e)
                    )
        return True

    def action_subscription_close_auto(self):
        self.ensure_one()
        close_reason = self.env['subscription.close.reason'].search(
            [('name', '=', 'Automatic closing')], limit=1)
        self.write({
            'close_reason_id': close_reason.id if close_reason else False,
            'close_reason_description': _("Automatically closed because the invoice remained unpaid."),
            'cancellation_date': fields.Date.today(),
            'recurring_invoice': False,
            'subscription_closed': True,
        })
        return True

    def _cron_subscription_expire(self):
        today = fields.Date.today()

        # Expire subscriptions whose validity (recurring_until) has passed
        to_expire = self.search([
            ('recurring_plan_id', '!=', False),
            ('subscription_expired', '=', False),
            ('subscription_closed', '=', False),
            ('state', 'in', ('sale', 'done')),
            ('recurring_until', '!=', False),
            ('recurring_until', '<=', today),
        ])
        for order in to_expire:
            order.action_subscription_expire()

        # Auto-close subscriptions whose invoice is unpaid past the plan closing days
        to_close = self.search([
            ('recurring_plan_id.automatic_closing', '=', True),
            ('subscription_status', 'in', ('in_progress', 'paused')),
            ('next_invoice_date', '!=', False),
            ('next_invoice_date', '<', today),
        ])
        for order in to_close:
            closing_days = order.recurring_plan_id.automatic_closing_days or 0
            if closing_days and (today - order.next_invoice_date).days >= closing_days:
                order.action_subscription_close_auto()

        return True

    def _cron_subscription_activity_plan(self):
        today = fields.Date.today()
        plans = self.env['subscription.activity.plan'].search([('activity_type_ids', '!=', False)])
        for plan in plans:
            for activity_type in plan.activity_type_ids:
                if not activity_type.mail_activity_type_id:
                    continue
                if plan.trigger == 'past_due':
                    orders = self.search([
                        ('recurring_plan_id.activity_plan_id', '=', plan.id),
                        ('subscription_status', '=', 'in_progress'),
                        ('recurring_invoice', '=', True),
                        ('next_invoice_date', '!=', False),
                        ('next_invoice_date', '<', today - relativedelta(days=plan.days_before or 7)),
                    ])
                else:
                    orders = self.search([
                        ('recurring_plan_id.activity_plan_id', '=', plan.id),
                        ('subscription_status', '=', 'in_progress'),
                        ('recurring_until', '!=', False),
                        ('recurring_until', '<=', today + relativedelta(days=plan.days_before or 7)),
                        ('recurring_until', '>', today),
                    ])
                for order in orders:
                    if order.activity_ids.filtered(
                            lambda a: a.activity_type_id.id == activity_type.mail_activity_type_id.id):
                        continue
                    order.activity_schedule(
                        activity_type.mail_activity_type_id.id,
                        summary=_("%s: %s") % (plan.name, order.name),
                        note=_("Automated activity for subscription %s (%s).") % (order.name, plan.name),
                        user_id=order.user_id.id or self.env.user.id,
                    )
        return True

    def action_subscription_pause(self):
        self.ensure_one()
        if self.subscription_status != 'in_progress':
            raise UserError(_("Only active subscriptions can be paused."))
        self.write({
            'paused_date': fields.Date.today(),
        })
        return True

    def action_subscription_restart(self):
        self.ensure_one()
        if self.subscription_status != 'paused':
            raise UserError(_("Only paused subscriptions can be restarted."))
        paused_duration = 0
        if self.paused_date:
            paused_duration = (fields.Date.today() - self.paused_date).days
        self.write({
            'paused_date': False,
            'paused_duration': (self.paused_duration or 0) + paused_duration,
        })
        if self.next_invoice_date:
            self.next_invoice_date = self.next_invoice_date + relativedelta(days=paused_duration)
        return True

    def action_subscription_close(self):
        self.ensure_one()
        if self.subscription_status in ('cancelled', 'expired'):
            raise UserError(_("Subscription is already closed or expired."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Close Subscription'),
            'res_model': 'subscription.close.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    def action_subscription_close_with_reason(self, close_reason_id=False, description=False):
        self.ensure_one()
        self.write({
            'close_reason_id': close_reason_id,
            'close_reason_description': description,
            'cancellation_date': fields.Date.today(),
            'recurring_invoice': False,
            'subscription_closed': True,
        })
        return True

    def portal_switch_plan(self, new_plan_id):
        self.ensure_one()
        new_plan = self.env['subscription.plan'].browse(new_plan_id)
        if not new_plan.exists() or new_plan not in self.recurring_plan_id.optional_plan_ids:
            raise UserError(_("This plan is not available as an alternative plan."))
        self.recurring_plan_id = new_plan.id
        return True

    def portal_prepare_add_product_order(self, product_id, quantity=1.0):
        self.ensure_one()
        product = self.env['product.product'].browse(product_id)
        if not product.exists() or not product.sale_ok:
            raise UserError(_("This product cannot be sold."))
        new_order = self._prepare_upsell_order()
        pricing = self.env['subscription.pricelist'].search([
            ('product_tmpl_id', '=', product.product_tmpl_id.id),
            ('plan_id', '=', self.recurring_plan_id.id),
        ], limit=1)
        line_vals = {
            'order_id': new_order.id,
            'product_id': product.id,
            'product_uom_id': product.uom_id.id,
            'product_uom_qty': quantity,
        }
        if pricing and pricing.unit_price:
            line_vals['price_unit'] = pricing.unit_price
        self.env['sale.order.line'].create(line_vals)
        return new_order


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    product_subscription = fields.Boolean(related='product_id.product_tmpl_id.subscription', string="Has Subscription")
    recurring_invoice = fields.Boolean(string="Recurring Invoice", default=True)
    recurring_next_date = fields.Date(string="Recurring Next Date")
    recurring_invoice_count = fields.Integer(string="Invoice Count", default=0)
    recurring_invoice_limit = fields.Integer(string="Invoice Limit", default=0)


class SubscriptionCloseWizard(models.TransientModel):
    _name = 'subscription.close.wizard'
    _description = 'Subscription Close Wizard'

    order_id = fields.Many2one('sale.order', string="Subscription", required=True)
    close_reason_id = fields.Many2one('subscription.close.reason', string="Close Reason", ondelete='set null')
    close_reason_description = fields.Text(string="Description")

    def action_close(self):
        self.ensure_one()
        self.order_id.write({
            'close_reason_id': self.close_reason_id.id,
            'close_reason_description': self.close_reason_description,
            'cancellation_date': fields.Date.today(),
            'recurring_invoice': False,
            'subscription_closed': True,
        })
        return {'type': 'ir.actions.act_window_close'}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    subscription = fields.Boolean(string="Subscription")
    subscription_pricelist_ids = fields.One2many(
        'subscription.pricelist', 'product_tmpl_id',
        string="Subscription Pricelist"
    )
