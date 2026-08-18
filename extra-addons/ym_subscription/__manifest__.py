{
    'name': "ym_subscription",

    'summary': "Subscription Management — Recurring Plans, MRR Tracking, Renewals & Lifecycle",

    'description': """
Subscription Management Module for Odoo Community
===================================================
- Mark products as subscription products
- Assign recurring plans (monthly, quarterly, annual, etc.)
- Manage subscription lifecycle: Draft → In Progress → Paused → Expired → Cancelled
- Header actions: Renew, Upsell, Pause, Restart, Close
- MRR (Monthly Recurring Revenue) computation and tracking
- Automatic recurring invoice generation via scheduled action
- Kanban view grouped by subscription status
- Reporting: Ym-Subscription Analysis, MRR Analysis
    """,

    'author': "YM Media",
    'website': "https://www.yourcompany.com",

    'category': 'Sales/Ym-Subscription',
    'version': '19.0.1.7.0',
    'application': True,

    # any module necessary for this one to work correctly
    'depends': ['base', 'product', 'sale', 'account', 'mail', 'portal', 'website'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'data/cron_data.xml',
        'data/subscription_data.xml',
        'views/subscription_close_wizard.xml',
        'views/views.xml',
        'views/portal_templates.xml',
        'views/templates.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
}
