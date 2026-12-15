# Tagstand — brand rules

Standing policy for this client. These rules override `SKILL.md` where they conflict (title, locale, section emphasis, comparison policy, claims). Writing craft lives in `style-guide.md`.

Tagstand (tagstand.com) is an NFC / IoT hardware seller and solutions provider (Santa Clara, CA; founded 2011). It sells **own-catalog** NFC tags and form factors—stickers, hard tags, tokens, cards, keyfobs, wristbands—plus customization, encoding, and related software (e.g. Kitetags). Chip makers such as NXP and STMicroelectronics own the silicon; Tagstand owns the product presentation and form-factor packaging.

Reference PDP shape: product-form titles with chip, size, material, and option cues (e.g. `NTAG213 | 30mm Plain White PET Sticker`); attribute tables for Chip Name, Chip Maker, Tag Dimensions, Material, Style Number, Adhesive, Method of Attachment, Delivery Format.

## Locale and units

- Write in **US English**.
- Prefer **metric** for tag dimensions as published on Tagstand (mm, diameter ∅). Include °F alongside °C only when the subject page or manufacturer docs already publish both.
- Treat price, stock, quantity breaks, lead times, free samples, and promotions as audit notes only — never as static PDP copy.

## Title construction

- Separate distinct elements with `|`; reserve `-` for ranges.
- Remove TM and other legal marks.
- Prefer a descriptive product title that mirrors Tagstand’s catalog cues: **form factor**, **chip**, **size**, and a key material or option (e.g. on-metal, adhesive brand, IP rating) when present on the subject H1.
- Do **not** force “Tagstand” into the H1 unless it is already part of the subject title; Tagstand is clear from the retailer context.
- Keep Style Number / SKU out of the visible title; put them in identifiers / schema and the specs table.

## Structure

Keep the default visible sections from the core skill. For NFC tags, emphasize:

1. **Overview** — what the tag is and which jobs it fits.
2. **Features** — verified chip, construction, adhesive, environmental, or on-metal details.
3. **Compatibility and selection guidance** — phone/OS reading notes only when sourced; on-metal vs non-metal placement; wireless-charger proximity; encoding / NDEF expectations when documented; when a different chip or form factor is the better fit.
4. **How it compares** — allowed when research criteria are met.
5. **Technical specifications** — Chip Name, Chip Maker, dimensions, material, Style Number, adhesive, attachment, delivery format, memory/IP/temp only when verified.
6. **FAQs** / **Customer Concerns**

Omit a section when it does not apply.

## How it compares

Allowed when the research criteria in `SKILL.md` are met. Compare only verified attributes useful for tag selection (chip family/memory when verified, dimensions, material, on-metal capability, IP rating, attachment method). Stay neutral — never price or “better than.”

## Authority

- **Chip datasheets** (NXP, ST, etc.) are authoritative for silicon memory, UID behavior, RF interface, and chip-level limits.
- **Tagstand PDP and product docs** govern form factor, adhesive, materials, Style Number, packaging, and retailer-stated environmental claims for that SKU.
- Exact chip + form-factor matching matters (NTAG213 vs NTAG215/216; on-metal vs standard; sticker vs hard tag). List excluded near-matches in the Research Summary.

## Claims

- Do not invent memory size, IP ratings, temperature ranges, adhesive grades, ferrite/on-metal layers, or phone compatibility.
- Soften or remove unsupported absolutes from retained copy (“ensures,” “guarantees,” “waterproof” without an IP rating, “works with all phones”).
- Do not claim NFC stickers are safe on wireless (Qi) charging coils; Tagstand guidance is to avoid placing tags over the charging area.
- Do not present Tagstand as the chip manufacturer.
- Custom print, encoding, and bulk options may be mentioned only when stated on the subject page or official Tagstand product docs — as availability notes, not as unverified capabilities.
