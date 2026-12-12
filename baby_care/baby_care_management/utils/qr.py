"""
QR code of each child (student): a plain-text card that any phone camera can
read, with the child's identity, class, parents and emergency contacts, and a
link to the child's record (opens only for signed-in staff with access).

Medical details are not written in the code (only whether the child has known
allergies / a chronic condition): a QR code can be read by anyone who sees it.

Generated on the fly with pyqrcode (shipped with Frappe), never stored.
"""
import frappe
from frappe import _
from frappe.utils import formatdate, get_url_to_form


def child_qr_text(doc):
    if isinstance(doc, str):
        doc = frappe.get_doc("Child", doc)
    facility = frappe.db.get_single_value("Nursery Settings", "facility_name") or "BabyCare"
    lines = [f"{facility} - {_('Child')}", f"ID: {doc.name}", f"{_('Name')}: {doc.full_name}"]
    if doc.date_of_birth:
        lines.append(f"{_('Date of Birth')}: {formatdate(doc.date_of_birth, 'dd-mm-yyyy')}")
    if doc.gender:
        lines.append(f"{_('Gender')}: {_(doc.gender)}")
    if doc.nursery_class:
        lines.append(f"{_('Class')}: {doc.nursery_class}")
    if doc.age_group:
        lines.append(f"{_('Age Group')}: {doc.age_group}")
    if doc.enrollment_status:
        lines.append(f"{_('Status')}: {_(doc.enrollment_status)}")
    for p in doc.parents:
        phone = frappe.db.get_value("Parent Profile", p.parent_profile, "mobile_no") or frappe.db.get_value("Parent Profile", p.parent_profile, "phone") or ""
        rel = f" ({_(p.relationship)})" if p.relationship else ""
        lines.append(f"{_('Parent')}: {p.parent_name or p.parent_profile}{rel} {phone}".rstrip())
    for c in doc.emergency_contacts:
        rel = f" ({c.relationship})" if c.relationship else ""
        lines.append(f"{_('Emergency')}: {c.full_name}{rel} {c.phone or ''}".rstrip())
    flags = []
    if doc.has_allergies:
        flags.append(_("Known allergies"))
    if doc.has_chronic_condition:
        flags.append(_("Chronic condition"))
    if flags:
        lines.append("! " + ", ".join(flags) + " - " + _("see the medical record"))
    lines.append(f"{_('Record')}: {get_url_to_form('Child', doc.name)}")
    return "\n".join(lines)


def qr_png_base64(text, scale=5):
    import pyqrcode

    code = pyqrcode.create(text, error="M", mode="binary", encoding="utf-8")
    return code.png_as_base64_str(scale=scale, quiet_zone=2)


def child_qr_image(child, scale=5):
    """data: URI of the child's QR code (also used by the print format)."""
    return "data:image/png;base64," + qr_png_base64(child_qr_text(child), scale)


@frappe.whitelist()
def get_child_qr(child, scale=5):
    doc = frappe.get_doc("Child", child)
    doc.check_permission("read")
    text = child_qr_text(doc)
    return {"child": doc.name, "full_name": doc.full_name, "text": text,
            "image": "data:image/png;base64," + qr_png_base64(text, int(scale or 5))}
