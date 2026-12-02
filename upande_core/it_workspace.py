# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""The IT Dashboard workspace, in the Upande CRM design.

The same four pieces the Upande CRM app uses, so the two read as one family:

  * an animated apps-screen tile (`upande-it-logo.svg`: a monitor's pulse line, the Upande arrow rises out of the screen,
    then it rests as the plain Upande badge);
  * a tile that opens the workspace's *sidebar* rather than a page;
  * a desk sidebar of sections with icons, shipped as the `IT Dashboard` module's Sidebar
    (`it_dashboard/sidebar/it_dashboard/it_dashboard.json`; this frappe keeps navigation per module);
  * a workspace body that is a Custom HTML Block tile grid, with live counts on the record tiles.

The Desktop Icon can only point at a `Workspace Sidebar` (or an External URL) on the Frappe versions we run, even where
the per-module `Sidebar` doctype exists, so a `Workspace Sidebar` of the same name is always built from the module's
sidebar file to give the tile a valid target.

All of it is site data (`standard = 0`), written from here on every migrate rather than shipped as fixtures: `bench migrate`
leaves an existing Workspace alone, `frappe.reload_doc` needs developer mode, and a standard Desktop Icon without a fixture
file is a candidate for deletion on the next sync. The files in this app are the source of truth, so anyone editing the
block or the sidebar in the UI should expect the next migrate to reset it.

Idempotent, and safe on a site that never had the old IT Operations workspace: it creates the new one.
"""

import json
import os

import frappe

APP = "upande_core"
OLD = "IT Operations"
NAME = "IT Dashboard"
LOGO = "/assets/upande_core/images/upande-it-logo.svg"
NAV_BLOCK = "IT Dashboard Navigation"
_BLOCK_SLUG = "it_dashboard_navigation"
URL = "/desk/it-dashboard"


def sync():
	_rename_old()
	_nav_block()
	_workspace()
	try:
		_workspace_sidebar()
	except Exception:
		# Never let navigation sugar fail a deploy; the error is logged, the tile falls back to a URL (see _tile_target),
		# and the next migrate retries.
		frappe.log_error(title="IT Dashboard: workspace sidebar")
	_desktop_icon()
	frappe.db.commit()


def _rename_old():
	if frappe.db.exists("Workspace", OLD):
		if frappe.db.exists("Workspace", NAME):
			# Both exist (an old fixture re-created the old one): the new one wins, so there is one workspace and one tile.
			frappe.delete_doc("Workspace", OLD, force=True, ignore_permissions=True)
		else:
			frappe.rename_doc("Workspace", OLD, NAME, force=True)
	# The old name's sidebar is dropped with it.
	if frappe.db.exists("Workspace Sidebar", OLD):
		frappe.delete_doc("Workspace Sidebar", OLD, force=True, ignore_permissions=True)


def _nav_block():
	base = os.path.join(os.path.dirname(__file__), "custom_html_block", _BLOCK_SLUG)
	src = {}
	for field, ext in (("html", "html"), ("style", "css"), ("script", "js")):
		with open(f"{base}.{ext}", encoding="utf-8") as fh:
			src[field] = fh.read()
	if frappe.db.exists("Custom HTML Block", NAV_BLOCK):
		doc = frappe.get_doc("Custom HTML Block", NAV_BLOCK)
	else:
		doc = frappe.new_doc("Custom HTML Block")
		doc.name = NAV_BLOCK
	doc.update(src)
	# Public: per-tile gating happens in the block's own script, and the dashboard page gates itself.
	doc.private = 0
	doc.set("roles", [])
	doc.save(ignore_permissions=True)


def _icon_link_types():
	"""The link types a Desktop Icon accepts on this site, or None when the field is not a Select (anything goes)."""
	field = frappe.get_meta("Desktop Icon").get_field("link_type")
	if not field or field.fieldtype != "Select":
		return None
	return {o.strip() for o in (field.options or "").split("\n") if o.strip()}


def _workspace_sidebar():
	"""Build the `Workspace Sidebar` the tile points at, from the module's sidebar file, as site data.

	Older Frappe 16 navigates only by `Workspace Sidebar` and never imports the module's sidebar file. Newer Frappe has
	the per-module `Sidebar`, but its Desktop Icon still only links to a `Workspace Sidebar`; build one there too unless
	the icon can point at the `Sidebar` itself."""
	if not frappe.db.exists("DocType", "Workspace Sidebar"):
		return
	allowed = _icon_link_types()
	if frappe.db.exists("DocType", "Sidebar") and (allowed is None or "Sidebar" in allowed):
		return
	path = os.path.join(os.path.dirname(__file__), "it_dashboard", "sidebar", "it_dashboard", "it_dashboard.json")
	with open(path, encoding="utf-8") as fh:
		src = json.load(fh)
	if frappe.db.exists("Workspace Sidebar", NAME):
		doc = frappe.get_doc("Workspace Sidebar", NAME)
	else:
		doc = frappe.new_doc("Workspace Sidebar")
		doc.name = NAME
	meta = frappe.get_meta("Workspace Sidebar")
	item_fields = {f.fieldname for f in frappe.get_meta("Workspace Sidebar Item").fields}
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
		doc.append("items", {k: v for k, v in row.items() if k in item_fields})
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
	# The module owns the sidebar (shipped in it_dashboard/sidebar/), so the workspace belongs to it.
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
	doc.set("custom_blocks", [{"custom_block_name": NAV_BLOCK, "label": NAV_BLOCK}])
	doc.content = json.dumps(
		[{"id": "itnav", "type": "custom_block", "data": {"custom_block_name": NAV_BLOCK, "col": 12}}]
	)
	doc.save(ignore_permissions=True)


def _tile_target():
	"""(link_type, link_to) for the apps-screen tile: a value the Select accepts, naming a record that exists.

	A sidebar first (opens its first link in the same tab), then the workspace where the icon accepts one, and last an
	External link to the workspace URL, which works but opens in a new tab."""
	allowed = _icon_link_types()

	def ok(link_type):
		return allowed is None or link_type in allowed

	for doctype in ("Sidebar", "Workspace Sidebar"):
		if ok(doctype) and frappe.db.exists("DocType", doctype) and frappe.db.exists(doctype, NAME):
			return doctype, NAME
	if ok("Workspace") and frappe.db.exists("Workspace", NAME):
		return "Workspace", NAME
	frappe.log_error(
		title="IT Dashboard: tile has no sidebar",
		message=f"No sidebar named {NAME!r} the Desktop Icon can link to; the tile opens {URL} as an External link.",
	)
	return "External", None


def _desktop_icon():
	"""The apps-screen tile: opens the sidebar in the same tab, wearing the animated mark. Reconciles the stored layouts
	too, which hold a copy of each icon's fields (see patches/it_operations_desktop_icon.py)."""
	if not frappe.db.exists("DocType", "Desktop Icon"):
		return
	name = frappe.db.get_value("Desktop Icon", {"icon_type": "App", "app": APP}, "name")
	# The label is the document's name and cannot be edited in place, so an icon still called after the app is renamed.
	if name and name != NAME and not frappe.db.exists("Desktop Icon", NAME):
		frappe.rename_doc("Desktop Icon", name, NAME, force=True)
		name = NAME
	doc = frappe.get_doc("Desktop Icon", name) if name else frappe.new_doc("Desktop Icon")
	link_type, link_to = _tile_target()
	wanted = {
		"label": NAME,
		"app": APP,
		"icon_type": "App",
		"bg_color": "gray",
		# A sidebar opens its first link in the same tab. An External link is origin-prefixed, so the desk treats it as
		# http and opens a new tab; it is only the last resort.
		"link_type": link_type,
		"link_to": link_to,
		# The URL for an External tile. Otherwise not used for navigation (link_type wins), but Frappe builds icons from
		# workspaces with .startswith() on an App icon's `link`; None there aborts icon generation for later workspaces.
		"link": URL,
		"logo_url": LOGO,
	}
	if not doc.is_new() and all(doc.get(k) == v for k, v in wanted.items()):
		icon = doc
	else:
		doc.update(wanted)
		doc.save(ignore_permissions=True)
		frappe.cache.delete_value("desktop_icons")
		icon = doc

	# The tile Frappe generated for the old workspace is a second, logo-less tile for the same place. It is found by its
	# label (the old name) or by pointing at the workspace, and is never the App tile.
	stale = set(frappe.get_all("Desktop Icon", filters={"label": OLD, "icon_type": ["!=", "App"]}, pluck="name"))
	stale |= set(
		frappe.get_all(
			"Desktop Icon", filters={"link_to": ["in", [OLD, NAME]], "icon_type": ["!=", "App"]}, pluck="name"
		)
	)
	stale.discard(icon.name)
	for stale_name in stale:
		frappe.delete_doc("Desktop Icon", stale_name, force=True, ignore_permissions=True)

	from upande_core.patches import it_operations_desktop_icon as layouts

	row = frappe.db.get_value("Desktop Icon", icon.name, layouts.FIELDS, as_dict=True)
	if row:
		layouts._fix_layouts(row)
