# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    'name': 'Bills and Credit Notes: Two-Step Approval',
    'summary': 'A vendor bill or customer credit note is reviewed, then approved, before it '
               'can be posted. Two per-user approval levels, granted on the user form under '
               'Accounting, with an optional chosen approver and substitute.',
    # A short description stops Odoo from rendering README.md as RST.
    'description': 'Two-step approval (review, then approve) of vendor bills and '
                   'credit notes before posting. See README.md.',
    'version': '18.0.1.5.1',
    'category': 'Accounting/Accounting',
    'author': 'Goodahead Oy',
    'website': 'https://www.goodahead.com/',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'security/res_groups.xml',
        'security/ir.model.access.csv',
        'data/mail_activity_type.xml',
        'wizard/bill_approval_refusal_views.xml',
        'wizard/bill_approval_review_views.xml',
        'views/account_move_views.xml',
        'views/res_users_views.xml',
    ],
    # A duplicate OWL template name silently breaks the whole web.assets_web bundle, so keep
    # template names in these files unique.
    'assets': {
        'web.assets_backend': [
            'goodahead_bill_approval/static/src/js/bill_approval_menu.js',
            'goodahead_bill_approval/static/src/xml/bill_approval_menu.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
}
