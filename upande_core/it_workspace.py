
# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""The IT Dashboard workspace, in the Upande CRM design."""

import json
import os

import frappe

APP = "upande_core"
OLD = "IT Operations"
NAME = "IT Dashboard"
LOGO = "/assets/upande_core/images/upande-it-logo.svg"
NAV_BLOCK = "IT Dashboard Navigation"
_BLOCK_SLUG = "it_dashboard_navigation"


def sync():
    _rename_old()
    _nav_block()
    _workspace()

    try:
        _legacy_sidebar()
    except Exception:
        frappe.log_error(title="IT Dashboard: legacy sidebar")

    _desktop_icon()
    frappe.db.commit()


def _rename_old():
    if frappe.db.exists("Workspace", OLD):
        if frappe.db.exists("Workspace", NAME):
            frappe.delete_doc(
                "Workspace",
                OLD,
                force=True,
                ignore_permissions=True
            )
        else:
            frappe.rename_doc(
                "Workspace",
                OLD,
                NAME,
                force=True
            )

    if frappe.db.exists("Workspace Sidebar", OLD):
        frappe.delete_doc(
            "Workspace Sidebar",
            OLD,
            force=True,
            ignore_permissions=True
        )


def _nav_block():
    base = os.path.join(
        os.path.dirname(__file__),
        "custom_html_block",
        _BLOCK_SLUG
    )

    src = {}

    for field, ext in (
        ("html", "html"),
        ("style", "css"),
        ("script", "js")
    ):
        with open(f"{base}.{ext}", encoding="utf-8") as fh:
            src[field] = fh.read()

    if frappe.db.exists("Custom HTML Block", NAV_BLOCK):
        doc = frappe.get_doc("Custom HTML Block", NAV_BLOCK)
    else:
        doc = frappe.new_doc("Custom HTML Block")
        doc.name = NAV_BLOCK

    doc.update(src)
    doc.private = 0
    doc.set("roles", [])
    doc.save(ignore_permissions=True)


def _legacy_sidebar():
    """Create legacy Workspace Sidebar only on older Frappe versions."""

    if (
        frappe.db.exists("DocType", "Sidebar")
        or not frappe.db.exists("DocType", "Workspace Sidebar")
    ):
        return

    path = os.path.join(
        os.path.dirname(__file__),
        "it_dashboard",
        "sidebar",
        "it_dashboard",
        "it_dashboard.json"
    )

    with open(path, encoding="utf-8") as fh:
        src = json.load(fh)

    if frappe.db.exists("Workspace Sidebar", NAME):
        doc = frappe.get_doc("Workspace Sidebar", NAME)
    else:
        doc = frappe.new_doc("Workspace Sidebar")
        doc.name = NAME

    meta = frappe.get_meta("Workspace Sidebar")

    item_fields = {
        f.fieldname
        for f in frappe.get_meta("Workspace Sidebar Item").fields
    }

    doc.title = NAME

    if meta.has_field("header_icon"):
        doc.header_icon = src.get("header_icon")

    if meta.has_field("module") and frappe.db.exists("Module Def", NAME):
        doc.module = NAME
    elif meta.has_field("module") and not doc.get("module"):
        doc.module = "Upande Core"

    if meta.has_field("app"):
        doc.app = APP

    doc.set("items", [])

    for row in src["items"]:
        doc.append(
            "items",
            {k: v for k, v in row.items() if k in item_fields}
        )

    doc.flags.ignore_links = True
    doc.save(ignore_permissions=True)


def _workspace():
    if frappe.db.exists("Workspace", NAME):
        doc = frappe.get_doc("Workspace", NAME)
    else:
        doc = frappe.new_doc("Workspace")
        doc.name = NAME
        doc.public = 1
        doc.sequence_id = 1

    if frappe.db.exists("Module Def", NAME):
        doc.module = NAME
    elif not doc.module:
        doc.module = "Upande Core"

    doc.label = NAME
    doc.title = NAME
    doc.icon = "monitor"
    doc.is_hidden = 0

    doc.set("shortcuts", [])
    doc.set("links", [])

    doc.set(
        "custom_blocks",
        [{
            "custom_block_name": NAV_BLOCK,
            "label": NAV_BLOCK
        }]
    )

    doc.content = json.dumps([
        {
            "id": "itnav",
            "type": "custom_block",
            "data": {
                "custom_block_name": NAV_BLOCK,
                "col": 12
            }
        }
    ])

    doc.save(ignore_permissions=True)


def _desktop_icon():
    """Create or update the IT Dashboard Desktop Icon."""

    if not frappe.db.exists("DocType", "Desktop Icon"):
        return

    name = frappe.db.get_value(
        "Desktop Icon",
        {
            "icon_type": "App",
            "app": APP
        },
        "name"
    )

    if name and name != NAME:
        if not frappe.db.exists("Desktop Icon", NAME):
            frappe.rename_doc(
                "Desktop Icon",
                name,
                NAME,
                force=True
            )
            name = NAME

    doc = (
        frappe.get_doc("Desktop Icon", name)
        if name
        else frappe.new_doc("Desktop Icon")
    )

    # Use the current Workspace link target instead of the
    # legacy Workspace Sidebar target.
    if frappe.db.exists("DocType", "Sidebar"):
        link_type = "Workspace"
    else:
        link_type = "Workspace Sidebar"

    wanted = {
        "label": NAME,
        "app": APP,
        "icon_type": "App",
        "bg_color": "gray",
        "link_type": link_type,
        "link_to": NAME,
        "link": "/desk/it-dashboard",
        "logo_url": LOGO,
    }

    if not doc.is_new() and all(
        doc.get(k) == v for k, v in wanted.items()
    ):
        icon = doc
    else:
        doc.update(wanted)
        doc.save(ignore_permissions=True)

        frappe.cache.delete_value("desktop_icons")
        icon = doc

    # Remove duplicate legacy tiles.
    stale = set(
        frappe.get_all(
            "Desktop Icon",
            filters={
                "label": OLD,
                "icon_type": ["!=", "App"]
            },
            pluck="name"
        )
    )

    stale |= set(
        frappe.get_all(
            "Desktop Icon",
            filters={
                "link_to": ["in", [OLD, NAME]],
                "icon_type": ["!=", "App"]
            },
            pluck="name"
        )
    )

    for stale_name in stale:
        frappe.delete_doc(
            "Desktop Icon",
            stale_name,
            force=True,
            ignore_permissions=True
        )

    from upande_core.patches import it_operations_desktop_icon as layouts

    row = frappe.db.get_value(
        "Desktop Icon",
        icon.name,
        layouts.FIELDS,
        as_dict=True
    )

    if row:
        layouts._fix_layouts(row)
