# Timac Agro Algérie: product database bundle (single file)

Generated 2026-12-08 from https://timacagro.dz/ (French catalogue). Everything is in this one file.

## Instructions for Claude Code

Split this file into a `timac/` project folder:

1. Write the content of the `products.json` block (section 2) to `timac/products.json`. It is a UTF-8 JSON array of 16 product records.
2. Write the `crop_programmes.json` block (section 3) to `timac/crop_programmes.json` (63 records).
3. Write the `crawl_index.json` block (section 4) to `timac/sources/crawl_index.json`.
4. Write the scripts in section 5 to `timac/download_images.ps1` / `timac/download_images.sh`, then run one of them from the `timac` folder to fetch the 16 product images into `timac/images/`. After that, set `image_status` to `"downloaded"` and fill `image_files` in each record (the target names are already in `image_files_expected`).
5. Optional: section 6 regenerates a flat `products.csv`.
6. Section 1 is the extraction log. Save it as `timac/log.md`.

Key facts: 16 products (9 fertilisants, 7 biostimulants), all `found_in: "website_only"` (no PDFs were provided). No doses are published on the site, so `dose` is empty and crop programmes have null doses. Composition values for KSC I/II/III and FOSFACTYL were read from packshot images (`low_confidence: true`). The brochure links are dead or need a Roullier login. Full detail is in the log below.

---

## 1. log.md

# Timac Agro Algérie product database: extraction log

- Run date (scraped_at): 2026-12-08
- Website: https://timacagro.dz/ (French catalogue; every product also has an Arabic version, which has the same 16 products)
- PDF catalogs: **none were attached to the chat message.** No PDF data was merged, so every record is `found_in: "website_only"`.
  (Two PDFs found in the user's Downloads folder, `Catalogue-Nutrition-FR.pdf` and `FT-Céréales-11-2022-Fr.pdf`, were checked and are Profert documents, not Timac. They were not used.)

## Totals

| Item | Count |
|---|---|
| Products on the website (listing "16 produits", product sitemap, wp/v2/product FR items) | **16** |
| Records in products.json | **16** |
| Rows in products.csv | **16** |
| Duplicates removed | 0 (several products appear in the menu, the home page and the listings; deduplicated by URL/slug) |
| found_in = both / website_only / pdf_only | 0 / 16 / 0 |
| Conflicts recorded | 9, across 6 products (all are website-internal: page text vs packshot label or listing label; no PDF conflicts are possible) |
| Crop recommendation records (crop_programmes.json) | 63 (product × listed main crop) |
| Category split | Fertilisant 9 · Biostimulant 7 |

## Products missing key fields

- **Dose: missing for all 16.** No dose, rate or programme is published anywhere on the website. The brochures that might have them could not be retrieved (see below).
- **Composition with numeric values: missing for 10.** These are timasprint, ksc-sulfacid, ksc-mix, fertileader-469, maxifruit, fertileader-magical, fertileader-954, fertiactyl-gzb, fertiactyl-green-extreme and eurofit-max. Elements the page text mentions are listed with `value: null`.
  - Numeric composition comes from the **packshot label images** for KSC I (14-40-5 + 13 SO3, 0.1 B, 0.05 Cu, 0.1 Fe, 0.01 Mo, 0.1 Zn), KSC II (23-5-5 + 29 SO3, 0.1 Fe, 0.05 Mn, 0.1 Zn), KSC III (15-5-35 + 0.1 B, 0.1 Fe, 0.01 Mo) and FOSFACTYL (NP 3-22). These are flagged `low_confidence: true`, because they were read from an image and the % unit is implied, not printed.
  - It comes from the **product name** for BIOACTYL NPK 8-10-22 and D-Coder Superbe 6-8-18.
- **Target crops: none missing.** All 16 list "Principales cultures".
- **Packaging: missing for 1** (fertileader-469: no packaging on the page).
- Safety notes and compatibility notes: none published (null for all). Manufacturer: not stated per product (null). Origin is `unknown` for all 16 (see decisions).

## Images

- **All 16 products are image_status = "failed".** The original image URLs are recorded in `image_urls`, and the target file names in `image_files_expected` (`images/{product_id}_1.png`).
- Why: the cloud workspace's network policy blocks timacagro.dz (proxy 403). The built-in browser can display the images but does not save downloads. Chrome with the Claude extension was not connected. The local Linux shell on the PC could not start (not enough free disk space, needs about 17 GB). Passing about 8.6 MB of image bytes through the conversation was not practical.
- **Fix: run `download_images.ps1` in PowerShell (Windows) or `download_images.sh` from inside the timac folder.** It fetches the 16 originals at their largest size (the un-`-scaled` WordPress originals, up to 3151×4010 px), unedited, to the expected names. All 16 URLs were checked and return HTTP 200.
- One image per product. No image is shared between products. The `ksc2_new.png` that appears on every page is the header-menu thumbnail and was excluded. Logos, crop icons, packaging icons and banners were skipped.
- No PDF images were used (no PDFs).

## Technical sheets / sources/

Every product page has a "Télécharger la brochure" link. **No sheet could be downloaded:**
- 14 products link to `roullier.sharepoint.com/.../Catalogue produit Timac Agro Algerie.pdf`, which redirects to a Microsoft sign-in for the Roullier corporate tenant (not public).
- TIMASPRINT links to `api.roullier.com/.../engrais solides ALG.pdf`, which returns HTTP 404.
- MAXIFRUIT links to `api.roullier.com/.../leaflet Maxifruit.pdf`, which returns HTTP 404.

`sources/crawl_index.json` lists every page and document visited, with its status.

## Failed pages / downloads

- The 3 brochure URLs above (2 × 404, 1 × login required).
- 16 product images (environment limitation; script provided).
- No website page failed; all 45 pages and API endpoints returned 200.

## OCR'd pages

- None. There are no PDFs. Packshot labels were read visually from the website images (KSC I, KSC II, KSC III, FOSFACTYL composition; label names and sizes for the others). Those values carry `low_confidence: true` / `low_confidence_fields`.

## Coverage checks performed

- Listing pages `/produits/`, `/produits/nutrition-vegetale/` and `/products/nutrition-vegetale/`: each says "16 produits", no pagination.
- XML sitemaps: `product-sitemap1.xml` has 16 URLs. Crop, nutrition_type and nutrition sitemaps checked.
- HTML sitemap `/sitemap/`: 16 products.
- WordPress REST `wp/v2/product`: 32 items = the same 16 slugs × FR/AR. WooCommerce store API: the same 32. The `technology` post type is empty.
- Crop pages (`/cultures/ble|fruits|tomates/`): generic home-page content with no product programmes.
- All 10 blog articles were scanned for product names and doses: none found.
- Other countries' Timac sites were **not** used. All 16 products exist on the Algerian site, and the rules say to use the Algerian catalogue. No compositions or doses were imported from other markets.

## Decisions on ambiguous cases

1. **Crop programmes:** the site publishes none. `crop_programmes.json` holds the official "main crops" recommendation for each product (63 records) with `dose_value/dose_unit = null`. Method comes from the application format. Growth stage, timing and soil condition are filled only where the product text states them (e.g. KSC II vegetative growth; KSC III fruit sizing and ripening; Maxifruit flowering and fruit set; FOSFACTYL / D-Coder / BIOACTYL basal application; TIMASPRINT humus-poor, high-pH soils; FOSFACTYL neutral and alkaline soils).
2. **use_type** is the application method (soil / fertigation / foliar), because category already carries Fertilisant vs Biostimulant. FERTILEADER 469 is set to **foliar**: its page says "biostimulant foliaire" twice, while the listing card says "Fertirrigation liquide". Both are kept in `conflicts`.
3. **physical_form:** granular for "Granulé", liquid for the "Liquide foliaire" / "Fertirrigation liquide" formats. **null** for "Fertirrigation hydrosoluble" (KSC I/II/III/MIX), because the site says water-soluble but not whether it is powder or crystal. Not guessed; the raw label is kept in `physical_form_raw`.
4. **FERTIACTYL Green Extrême:** kept "liquid" (the site's format label), but packaging is sold by weight (Seau 5 kg) and the packshot box reads "2 x 12,5 KG". Both are logged as conflicts.
5. **Packaging icon alt text** (e.g. "25 kg" or "20 l" icon next to "Sac 50 kg" or "Bidon 10 l") is a generic template icon. The visible text label is used, and this is not counted as a conflict.
6. **Packshot names that differ from page names** (FERTILEADER 469 shows "Kaleo", FERTILEADER 954 shows "Vital", BIOACTYL shows "Superbe MPPA DUO", TIMASPRINT shows "ATB PLUS … MPPA DUO") are logged as name conflicts. The page name is kept as the main value.
7. **range_name:** "FERTILEADER" is explicit on the site ("gamme foliaire FERTILEADER®"). "KSC" and "FERTIACTYL" are inferred from the name prefix, and "MPPA DUO" from the packshot labels. The basis for each is in `field_sources.range_name`. Others are null.
8. **origin:** the site states at company level "Nous concevons et produisons ce que nous vendons", but gives no per-product manufacturing statement, and some packshots look imported (Spanish lot text on Sulfacid, a foreign-language label on the Green Extrême box). So `origin = "unknown"` and `manufacturer = null` for all, with `brand = "TIMAC AGRO"` (logo on every packshot). The footer says Timac Agro Algérie is a Roullier Group subsidiary.
9. **Units:** all already metric (kg, L). Packaging keeps `size_raw` (e.g. "Bidon 10 l"). Label values are kept as printed (SO3 not converted to S), with `value_raw` holding the original decimal-comma text.
10. **Certifications:** only stated claims are recorded (Maxifruit "homologué en Algérie, breveté dans le monde"; SEACTIV® registered as a seaweed-based nutritional agent). No registration numbers are published.
11. All advantages, technologies and taglines are stored as `technology_claims` with `marketing_claim: true` (FR original + EN translation).


---

## 2. products.json

```json
[
  {
    "id": "timasprint",
    "name": "TIMASPRINT",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "MPPA DUO",
    "category": "Fertilisant",
    "subcategory": "Granulé",
    "formulation": null,
    "physical_form": "granular",
    "physical_form_raw": "Granulé",
    "composition": [
      {
        "element": "organic matter",
        "value": null,
        "unit": null,
        "form": null,
        "note": "description mentions 'matières organiques' (no value)",
        "source": "website"
      },
      {
        "element": "S",
        "value": null,
        "unit": null,
        "form": null,
        "note": "sulphur supply mentioned (no value)",
        "source": "website"
      },
      {
        "element": "MgO",
        "value": null,
        "unit": null,
        "form": null,
        "note": "magnesium supply mentioned (no value)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 50.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 50 kg"
      }
    ],
    "use_type": "soil",
    "use_type_raw": "Granulé",
    "target_crops": [
      "Raisin",
      "Pêche",
      "Pomme",
      "Céréales"
    ],
    "target_crops_en": [
      "Grape",
      "Peach",
      "Apple",
      "Cereals"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Améliorer la structure du sol",
        "text_en": "Improves soil structure",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Optimiser l'absorption de l'azote grâce à l'apport en souffre et en magnésium",
        "text_en": "Optimises nitrogen uptake thanks to the supply of sulphur and magnesium",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Apporter des éléments nutritifs",
        "text_en": "Supplies nutrients",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : MPPA",
        "text_en": "Technology / feature: MPPA",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : ATB (Activation, Transport, Biostimulation)",
        "text_en": "Technology / feature: ATB (Activation, Transport, Biostimulation)",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Engrais solide sous forme granulée doté de la spécificité MPPA et à base d'éléments minéraux protégés",
    "tagline_en": "Solid granular fertiliser with the MPPA feature, based on protected mineral elements",
    "description_fr": "Timasprint est un engrais solide sous forme granulée, à base d'éléments minéraux protégés et matières organiques. Le complexe ATB (Activation, Transport, Biostimulation) qui rentre dans la composition du Timasprint le positionne comme leader dans les sols pauvres en humus avec un pH élevé, en effet, la technologie ATB permet : - Un apport d'éléments nutritifs équilibré et facilement assimilables par la plante, - Un apport en soufre pour mieux valoriser l'azote et favoriser la photosynthèse, - Stimulation de l'activité racinaire de la plante pour une meilleure assimilation des nutriments et de l'eau.",
    "description_en": "Timasprint is a solid granular fertiliser based on protected mineral elements and organic matter. The ATB complex (Activation, Transport, Biostimulation) included in Timasprint positions it as a leader for humus-poor soils with high pH; the ATB technology provides: - a balanced supply of nutrients that are easily assimilated by the plant, - a supply of sulphur to make better use of nitrogen and promote photosynthesis, - stimulation of the plant's root activity for better uptake of nutrients and water.",
    "image_files": [],
    "image_files_expected": [
      "images/timasprint_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/atb-plus-timasprint-mppa-duo-50kg-min.png",
      "https://timacagro.dz/app/uploads/sites/30/2025/10/atb-plus-timasprint-mppa-duo-50kg-min-scaled.png"
    ],
    "image_resolution_px": "3151x4010",
    "image_label_text": "ATB PLUS TIMASPRINT MPPA DUO – 50 KG",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://api.roullier.com/web-product/file/1X/engrais%20solides%20ALG.pdf",
    "pdf_status": "failed (HTTP 404)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/timasprint/",
    "country_source": "Algeria",
    "wp_post_id": 323,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Name 'MPPA DUO' printed on the packshot label; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [
      {
        "field": "name",
        "website_value": "TIMASPRINT",
        "other_value": "ATB PLUS TIMASPRINT MPPA DUO",
        "other_source": "packshot label image",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "TIMASPRINT",
        "reason": "page title kept"
      }
    ],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "ksc-sulfacid",
    "name": "KSC SULFACID",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "KSC",
    "category": "Fertilisant",
    "subcategory": "Fertirrigation liquide",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Fertirrigation liquide",
    "composition": [
      {
        "element": "N",
        "value": null,
        "unit": null,
        "form": null,
        "note": "nitrogen supply mentioned (no value)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 20.0,
        "unit": "L",
        "container": "Bidon",
        "container_en": "jerrycan",
        "size_raw": "Bidon 20 l"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation liquide",
    "target_crops": [
      "Tomates",
      "Pêche",
      "Abricot",
      "Melon"
    ],
    "target_crops_en": [
      "Tomato",
      "Peach",
      "Apricot",
      "Melon"
    ],
    "growth_stage": "Tout le cycle de production (whole production cycle)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Permet la libération des éléments nutritifs bloqués dans le sol",
        "text_en": "Releases nutrients locked up in the soil",
        "detail": "Avec la technologie LCN, le KSC Sulfacid permet de remobiliser pour la plante les nutriments qui sont bloqués dans le sol.",
        "detail_en": "With LCN technology, KSC Sulfacid remobilises nutrients locked in the soil and makes them available to the plant.",
        "marketing_claim": true
      },
      {
        "text": "Un apport équilibré et efficace en azote durant tout le cycle de production",
        "text_en": "A balanced, efficient nitrogen supply throughout the production cycle",
        "detail": "Avec son pouvoir acidifiant de la solution mère, le KSC Sulfacid améliore l'efficacité des fertilisants hydrosolubles en réduisant les blocages des éléments nutritifs.",
        "detail_en": "Through its acidifying effect on the stock solution, KSC Sulfacid improves the efficiency of water-soluble fertilisers by reducing nutrient lock-up.",
        "marketing_claim": true
      },
      {
        "text": "Système d'irrigation entretenu",
        "text_en": "Maintained irrigation system",
        "detail": "En plus de son effet acidifiant sur la solution mère et le pH du sol, le KSC Sulfacid permet de nettoyer le système d'irrigation et d'entretenir ce dernier contre l'accumulation du calcaire sur les goûteurs.",
        "detail_en": "In addition to its acidifying effect on the stock solution and soil pH, KSC Sulfacid cleans the irrigation system and protects it against limescale build-up on drippers.",
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : PhytActyl",
        "text_en": "Technology / feature: PhytActyl",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : LCN",
        "text_en": "Technology / feature: LCN",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Bien plus que des acides ...",
    "tagline_en": "Much more than acids ...",
    "description_fr": "Engrais hydrosoluble avec une spécificité appelée PhytActyl, dérivé d'extraits d'algues. Ce produit agit dans la zone racinaire et possède des effets tampon sur la salinité, la conductivité électrique et le pH, permettant une fertigation optimale et efficace en agissant comme un correcteur de carences hydrosoluble.",
    "description_en": "Water-soluble fertiliser with a feature called PhytActyl, derived from seaweed extracts. The product acts in the root zone and has buffering effects on salinity, electrical conductivity and pH, enabling optimal and efficient fertigation by acting as a water-soluble deficiency corrector.",
    "image_files": [],
    "image_files_expected": [
      "images/ksc-sulfacid_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/01/sulfacid-lcn_20l_30kg-624x798-1.png"
    ],
    "image_resolution_px": "624x798",
    "image_label_text": "Sulfacid LCN – 20 L (30 kg)",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-sulfacid/",
    "country_source": "Algeria",
    "wp_post_id": 303,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "growth_stage": "website (Détails text / tagline)",
      "range_name": "Inferred from product-name prefix KSC; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [
      {
        "field": "packaging",
        "website_value": "Bidon 20 l",
        "other_value": "20 L (30 kg)",
        "other_source": "packshot label image",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "Bidon 20 L",
        "reason": "consistent volume; label adds a mass of 30 kg"
      }
    ],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "ksc-mix",
    "name": "KSC MIX",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "KSC",
    "category": "Fertilisant",
    "subcategory": "Fertirrigation hydrosoluble",
    "formulation": null,
    "physical_form": null,
    "physical_form_raw": "Fertirrigation hydrosoluble",
    "composition": [
      {
        "element": "micronutrients",
        "value": null,
        "unit": null,
        "form": null,
        "note": "'oligo-éléments essentiels' mentioned (no values)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 5.0,
        "unit": "kg",
        "container": "Seau",
        "container_en": "bucket",
        "size_raw": "Seau 5 kg"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation hydrosoluble",
    "target_crops": [
      "Salade",
      "Orange",
      "Tomates",
      "Abricot",
      "Fraise",
      "Melon"
    ],
    "target_crops_en": [
      "Lettuce",
      "Orange",
      "Tomato",
      "Apricot",
      "Strawberry",
      "Melon"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Stimule le développement des racines",
        "text_en": "Stimulates root development",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Accroît l'absorption des nutriments par les racines",
        "text_en": "Increases nutrient uptake by the roots",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Soutient la croissance des cultures dans toutes les conditions",
        "text_en": "Supports crop growth in all conditions",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : PhytActyl",
        "text_en": "Technology / feature: PhytActyl",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Fertigation efficace avec des oligo-éléments essentiels",
    "tagline_en": "Efficient fertigation with essential trace elements",
    "description_fr": "Engrais hydrosoluble avec un ingrédient actif appelé PhytActyl, dérivé d'extraits d'algues. Ce produit agit dans la zone racinaire et possède des effets tampon sur la salinité, la conductivité électrique et le pH, permettant une fertigation optimale et efficace pour la culture. C'est aussi un correcteur de carences hydrosoluble.",
    "description_en": "Water-soluble fertiliser with an active ingredient called PhytActyl, derived from seaweed extracts. The product acts in the root zone and has buffering effects on salinity, electrical conductivity and pH, enabling optimal and efficient fertigation of the crop. It is also a water-soluble deficiency corrector.",
    "image_files": [],
    "image_files_expected": [
      "images/ksc-mix_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/ksc-mix.png"
    ],
    "image_resolution_px": "1051x751",
    "image_label_text": "KSC Mix PHYT-Actyl – 5 kg (no analysis printed)",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "country_source": "Algeria",
    "wp_post_id": 301,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Inferred from product-name prefix KSC; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "ksc-iii",
    "name": "KSC III",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "KSC",
    "category": "Fertilisant",
    "subcategory": "Fertirrigation hydrosoluble",
    "formulation": "15-5-35",
    "physical_form": null,
    "physical_form_raw": "Fertirrigation hydrosoluble",
    "composition": [
      {
        "element": "N",
        "value": 15.0,
        "unit": "%",
        "form": null,
        "value_raw": "15",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "P2O5",
        "value": 5.0,
        "unit": "%",
        "form": null,
        "value_raw": "5",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "K2O",
        "value": 35.0,
        "unit": "%",
        "form": null,
        "value_raw": "35",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "B",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Fe",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Mo",
        "value": 0.01,
        "unit": "%",
        "form": null,
        "value_raw": "0,01",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      }
    ],
    "packaging": [
      {
        "size": 25.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 25 kg"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation hydrosoluble",
    "target_crops": [
      "Pomme",
      "Pomme de terre",
      "Pêche",
      "Poire",
      "Poivrons"
    ],
    "target_crops_en": [
      "Apple",
      "Potato",
      "Peach",
      "Pear",
      "Sweet pepper"
    ],
    "growth_stage": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Apporte un effet anti-stress grâce aux extraits d'algues",
        "text_en": "Provides an anti-stress effect thanks to seaweed extracts",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Assure la disponibilité des éléments nutritifs dont la rizohsphére notamment la potasse K, en assurant une meilleure migration des réserves vers les fruits",
        "text_en": "Ensures nutrient availability in the rhizosphere, notably potash (K), with better migration of reserves to the fruit",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Soutient le développement racinaire et végétatif aux derniers stades de la culture grâce à son effet anti sénescence.",
        "text_en": "Supports root and vegetative development in the late crop stages thanks to its anti-senescence effect.",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : PhytActyl",
        "text_en": "Technology / feature: PhytActyl",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Fertigation efficace pour tirer le meilleur parti de vos cultures.",
    "tagline_en": "Efficient fertigation to get the most out of your crops.",
    "description_fr": "Engrais hydrosoluble avec un ingrédient actif appelé PhytActyl, à base d'extraits d'algues. Ce produit agit dans la zone racinaire et exerce des effets tampon sur la salinité, la conductivité électrique et le pH, permettant une fertigation maximale et efficace pour la culture. Il est notamment utilisé durant la période de grossissement et maturation des fruits",
    "description_en": "Water-soluble fertiliser with an active ingredient called PhytActyl, based on seaweed extracts. The product acts in the root zone and exerts buffering effects on salinity, electrical conductivity and pH, enabling maximal and efficient fertigation of the crop. It is used in particular during fruit sizing and ripening.",
    "image_files": [],
    "image_files_expected": [
      "images/ksc-iii_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/ksc3_new.png"
    ],
    "image_resolution_px": "1299x1464",
    "image_label_text": "KSC III PHYT-Actyl – 25 kg – 15-5-35 / 0,1 B - 0,1 Fe - 0,01 Mo",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
    "country_source": "Algeria",
    "wp_post_id": 299,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website packshot label image (ksc3_new.png)",
      "formulation": "website packshot label image",
      "growth_stage": "website (Détails text / tagline)",
      "range_name": "Inferred from product-name prefix KSC; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": true,
    "low_confidence_fields": [
      "composition",
      "formulation"
    ],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "ksc-ii",
    "name": "KSC II",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "KSC",
    "category": "Fertilisant",
    "subcategory": "Fertirrigation hydrosoluble",
    "formulation": "23-5-5",
    "physical_form": null,
    "physical_form_raw": "Fertirrigation hydrosoluble",
    "composition": [
      {
        "element": "N",
        "value": 23.0,
        "unit": "%",
        "form": null,
        "value_raw": "23",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "P2O5",
        "value": 5.0,
        "unit": "%",
        "form": null,
        "value_raw": "5",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "K2O",
        "value": 5.0,
        "unit": "%",
        "form": null,
        "value_raw": "5",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "SO3",
        "value": 29.0,
        "unit": "%",
        "form": null,
        "value_raw": "29",
        "note": "unit % implied; not printed; label shows SO3 (S = SO3 x 0.4 not computed)",
        "source": "website (packshot label image)"
      },
      {
        "element": "Fe",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Mn",
        "value": 0.05,
        "unit": "%",
        "form": null,
        "value_raw": "0,05",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Zn",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      }
    ],
    "packaging": [
      {
        "size": 25.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 25 kg"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation hydrosoluble",
    "target_crops": [
      "Abricot",
      "Poire",
      "Fraise",
      "Concombre"
    ],
    "target_crops_en": [
      "Apricot",
      "Pear",
      "Strawberry",
      "Cucumber"
    ],
    "growth_stage": "Croissance végétative (vegetative growth)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Stimule un développement racinaire continu",
        "text_en": "Stimulates continuous root development",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Assure la disponibilité des éléments nutritifs dont la Rhizosphère",
        "text_en": "Ensures nutrient availability in the rhizosphere",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Apporte un effet Anti-stress grace aux extraits d'algues",
        "text_en": "Provides an anti-stress effect thanks to seaweed extracts",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : PhytActyl",
        "text_en": "Technology / feature: PhytActyl",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Augmenter la croissance végétative de vos cultures",
    "tagline_en": "Increase the vegetative growth of your crops",
    "description_fr": "Engrais hydrosoluble avec un ingrédient actif appelé PhytActyl, à base d'extraits d'algues. Ce produit agit dans la zone racinaire et exerce des effets tampon sur la salinité, la conductivité électrique et le pH, permettant une fertigation maximale et efficace pour la culture. Il est notamment nécessaire dans la période de croissance végétative des cultures .",
    "description_en": "Water-soluble fertiliser with an active ingredient called PhytActyl, based on seaweed extracts. The product acts in the root zone and exerts buffering effects on salinity, electrical conductivity and pH, enabling maximal and efficient fertigation of the crop. It is needed in particular during the crops' vegetative growth period.",
    "image_files": [],
    "image_files_expected": [
      "images/ksc-ii_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/ksc2_new.png"
    ],
    "image_resolution_px": "1299x1464",
    "image_label_text": "KSC II PHYT-Actyl – 25 kg – 23-5-5 / 29 SO3 - 0,1 Fe - 0,05 Mn - 0,1 ZN",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-ii/",
    "country_source": "Algeria",
    "wp_post_id": 297,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website packshot label image (ksc2_new.png)",
      "formulation": "website packshot label image",
      "growth_stage": "website (Détails text / tagline)",
      "range_name": "Inferred from product-name prefix KSC; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": true,
    "low_confidence_fields": [
      "composition",
      "formulation"
    ],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "ksc-i",
    "name": "KSC I",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "KSC",
    "category": "Fertilisant",
    "subcategory": "Fertirrigation hydrosoluble",
    "formulation": "14-40-5",
    "physical_form": null,
    "physical_form_raw": "Fertirrigation hydrosoluble",
    "composition": [
      {
        "element": "N",
        "value": 14.0,
        "unit": "%",
        "form": null,
        "value_raw": "14",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "P2O5",
        "value": 40.0,
        "unit": "%",
        "form": null,
        "value_raw": "40",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "K2O",
        "value": 5.0,
        "unit": "%",
        "form": null,
        "value_raw": "5",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "SO3",
        "value": 13.0,
        "unit": "%",
        "form": null,
        "value_raw": "13",
        "note": "unit % implied; not printed; label shows SO3 (S = SO3 x 0.4 not computed)",
        "source": "website (packshot label image)"
      },
      {
        "element": "B",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Cu",
        "value": 0.05,
        "unit": "%",
        "form": null,
        "value_raw": "0,05",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Fe",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Mo",
        "value": 0.01,
        "unit": "%",
        "form": null,
        "value_raw": "0,01",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "Zn",
        "value": 0.1,
        "unit": "%",
        "form": null,
        "value_raw": "0,1",
        "note": "unit % implied; not printed",
        "source": "website (packshot label image)"
      }
    ],
    "packaging": [
      {
        "size": 25.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 25 kg"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation hydrosoluble",
    "target_crops": [
      "Tomates",
      "Abricot",
      "Poivrons",
      "Melon"
    ],
    "target_crops_en": [
      "Tomato",
      "Apricot",
      "Sweet pepper",
      "Melon"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Favorise le développement racinaire",
        "text_en": "Promotes root development",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Améliore l'absorption des nutriments par les racines",
        "text_en": "Improves nutrient uptake by the roots",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Apporte un effet anti-stress grâce aux extraits d'algues",
        "text_en": "Provides an anti-stress effect thanks to seaweed extracts",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : PhytActyl",
        "text_en": "Technology / feature: PhytActyl",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Fertigation efficace pour tirer le meilleur parti de vos cultures",
    "tagline_en": "Efficient fertigation to get the most out of your crops",
    "description_fr": "Engrais hydrosoluble avec un ingrédient actif appelé PhytActyl, à base d'extraits d'algues. Ce produit agit dans la zone racinaire et exerce des effets tampon sur la salinité, la conductivité électrique et le pH, permettant une fertigation maximale et efficace pour la culture",
    "description_en": "Water-soluble fertiliser with an active ingredient called PhytActyl, based on seaweed extracts. The product acts in the root zone and exerts buffering effects on salinity, electrical conductivity and pH, enabling maximal and efficient fertigation of the crop.",
    "image_files": [],
    "image_files_expected": [
      "images/ksc-i_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/ksc1_new.png"
    ],
    "image_resolution_px": "1299x1464",
    "image_label_text": "KSC I PHYT-Actyl – 25 kg – 14-40-5 / 13 SO3 - 0,1 B - 0,05 Cu - 0,1 Fe - 0,01 Mo - 0,1 ZN",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-i/",
    "country_source": "Algeria",
    "wp_post_id": 295,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website packshot label image (ksc1_new.png)",
      "formulation": "website packshot label image",
      "range_name": "Inferred from product-name prefix KSC; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": true,
    "low_confidence_fields": [
      "composition",
      "formulation"
    ],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "fosfactyl",
    "name": "FOSFACTYL",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "MPPA DUO",
    "category": "Fertilisant",
    "subcategory": "Granulé",
    "formulation": "NP 3-22",
    "physical_form": "granular",
    "physical_form_raw": "Granulé",
    "composition": [
      {
        "element": "N",
        "value": 3.0,
        "unit": "%",
        "form": null,
        "value_raw": "3",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "P2O5",
        "value": 22.0,
        "unit": "%",
        "form": null,
        "value_raw": "22",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (packshot label image)"
      },
      {
        "element": "S",
        "value": null,
        "unit": null,
        "form": null,
        "value_raw": null,
        "note": "supply mentioned in page text (no value)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 50.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 50 kg"
      }
    ],
    "use_type": "soil",
    "use_type_raw": "Granulé",
    "target_crops": [
      "Pomme de terre",
      "Raisin",
      "Céréales"
    ],
    "target_crops_en": [
      "Potato",
      "Grape",
      "Cereals"
    ],
    "growth_stage": "Fumure de fond (basal application)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Apporter des unités de phosphore protégées contre la rétrogradation",
        "text_en": "Supplies phosphorus units protected against retrogradation",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Favoriser un bon développement racinaire",
        "text_en": "Promotes good root development",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Apporter le souffre nécessaire à la croissance des végétaux et à la synthèse des protéines",
        "text_en": "Supplies the sulphur needed for plant growth and protein synthesis",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : MPPA DUO",
        "text_en": "Technology / feature: MPPA DUO",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : TOP-PHOS",
        "text_en": "Technology / feature: TOP-PHOS",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Le phosphore complexé nouvelle génération",
    "tagline_en": "Next-generation complexed phosphorus",
    "description_fr": "Engrais de fond à base de phosphore complexé stimulant la croissance végétative et racinaire. Il est adapté aux sols neutres et basiques pour une meilleure disponibilité et assimilation des éléments nutritifs par la plante.",
    "description_en": "Basal fertiliser based on complexed phosphorus that stimulates vegetative and root growth. It is suited to neutral and alkaline soils for better availability and uptake of nutrients by the plant.",
    "image_files": [],
    "image_files_expected": [
      "images/fosfactyl_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/fosfactyl-3-22-mppa-duo-50kg.png",
      "https://timacagro.dz/app/uploads/sites/30/2025/10/fosfactyl-3-22-mppa-duo-50kg-scaled.png"
    ],
    "image_resolution_px": "3151x4010",
    "image_label_text": "FOSFACTYL NP 3-22 MPPA DUO – TOP-PHOS inside – 50 KG",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/fosfactyl/",
    "country_source": "Algeria",
    "wp_post_id": 293,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website packshot label image (fosfactyl-3-22-mppa-duo-50kg.png)",
      "formulation": "website packshot label image",
      "growth_stage": "website (Détails text / tagline)",
      "range_name": "Name 'MPPA DUO' printed on the packshot label; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": true,
    "low_confidence_fields": [
      "composition",
      "formulation"
    ],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "d-coder-superbe-6-8-18",
    "name": "D-Coder Superbe 6-8-18",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": null,
    "category": "Fertilisant",
    "subcategory": "Granulé",
    "formulation": "6-8-18",
    "physical_form": "granular",
    "physical_form_raw": "Granulé",
    "composition": [
      {
        "element": "N",
        "value": 6.0,
        "unit": "%",
        "form": null,
        "value_raw": "6",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (product name)"
      },
      {
        "element": "P2O5",
        "value": 8.0,
        "unit": "%",
        "form": null,
        "value_raw": "8",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (product name)"
      },
      {
        "element": "K2O",
        "value": 18.0,
        "unit": "%",
        "form": null,
        "value_raw": "18",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (product name)"
      }
    ],
    "packaging": [
      {
        "size": 50.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 50 kg"
      }
    ],
    "use_type": "soil",
    "use_type_raw": "Granulé",
    "target_crops": [
      "Pomme de terre",
      "Raisin",
      "Pêche",
      "Olive"
    ],
    "target_crops_en": [
      "Potato",
      "Grape",
      "Peach",
      "Olive"
    ],
    "growth_stage": "Fumure de fond (basal application)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Mobiliser et protéger les éléments nutritifs contre les phénomènes de blocage",
        "text_en": "Mobilises nutrients and protects them against lock-up",
        "detail": "Multiplie l'activité rhizosphérique en complexant et en mobilisant les nutriments rétrogradés.",
        "detail_en": "Multiplies rhizosphere activity by complexing and mobilising retrograded nutrients.",
        "marketing_claim": true
      },
      {
        "text": "Stimuler l'activité racinaire pour une meilleure absorption",
        "text_en": "Stimulates root activity for better uptake",
        "detail": "Amplifie la libération des signaux émis par la plante lorsqu'elle a un besoin nutritionnel.",
        "detail_en": "Amplifies the release of the signals the plant emits when it has a nutritional need.",
        "marketing_claim": true
      },
      {
        "text": "Apporter des nutriments à la demande de la plante via une interaction chimique",
        "text_en": "Supplies nutrients on the plant's demand through a chemical interaction",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : D-CODER",
        "text_en": "Technology / feature: D-CODER",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Doté d'une technologie permettant d'interpréter les signaux chimiques émis par la plante",
    "tagline_en": "Equipped with a technology that interprets the chemical signals emitted by the plant",
    "description_fr": "Le D CODER est un engrais de fond, granulé, dont la technologie permet d'interpréter les signaux chimiques émis par la plante lorsque celle-ci a un besoin nutritionnel, libérant ainsi les nutriments qui le composent.",
    "description_en": "D CODER is a granular basal fertiliser whose technology interprets the chemical signals emitted by the plant when it has a nutritional need, thereby releasing the nutrients it contains.",
    "image_files": [],
    "image_files_expected": [
      "images/d-coder-superbe-6-8-18_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/d-coder-superbe-50kg-min.png",
      "https://timacagro.dz/app/uploads/sites/30/2025/10/d-coder-superbe-50kg-min-scaled.png"
    ],
    "image_resolution_px": "3100x4058",
    "image_label_text": "D-CODER SUPERBE – 50 KG",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/d-coder-superbe-6-8-18/",
    "country_source": "Algeria",
    "wp_post_id": 271,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (product name)",
      "formulation": "website (product name)",
      "growth_stage": "website (Détails text / tagline)",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "bioactyl-npk-8-10-22",
    "name": "BIOACTYL NPK 8-10-22",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "MPPA DUO",
    "category": "Fertilisant",
    "subcategory": "Granulé",
    "formulation": "NPK 8-10-22",
    "physical_form": "granular",
    "physical_form_raw": "Granulé",
    "composition": [
      {
        "element": "N",
        "value": 8.0,
        "unit": "%",
        "form": null,
        "value_raw": "8",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (product name)"
      },
      {
        "element": "P2O5",
        "value": 10.0,
        "unit": "%",
        "form": null,
        "value_raw": "10",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (product name)"
      },
      {
        "element": "K2O",
        "value": 22.0,
        "unit": "%",
        "form": null,
        "value_raw": "22",
        "note": "unit % implied by the N-P-K grade convention; not printed",
        "source": "website (product name)"
      },
      {
        "element": "S",
        "value": null,
        "unit": null,
        "form": null,
        "value_raw": null,
        "note": "supply mentioned in page text (no value)",
        "source": "website"
      },
      {
        "element": "MgO",
        "value": null,
        "unit": null,
        "form": null,
        "value_raw": null,
        "note": "supply mentioned in page text (no value)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 50.0,
        "unit": "kg",
        "container": "Sac",
        "container_en": "bag",
        "size_raw": "Sac 50 kg"
      }
    ],
    "use_type": "soil",
    "use_type_raw": "Granulé",
    "target_crops": [
      "Pomme de terre",
      "Tomates"
    ],
    "target_crops_en": [
      "Potato",
      "Tomato"
    ],
    "growth_stage": "Fumure de fond (basal application)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Mobiliser des éléments bloqués dans le sol",
        "text_en": "Mobilises elements locked in the soil",
        "detail": "Tous les éléments nutritifs présents dans le Bioactyl Superbe sont protégés contre les phénomènes de blocage dans le sol, et ne sont disponibles qu'aux besoins des cultures.",
        "detail_en": "All nutrients in Bioactyl Superbe are protected against lock-up in the soil and become available only as the crop needs them.",
        "marketing_claim": true
      },
      {
        "text": "Assurer la disponibilité des éléments nutritifs tout au long du cycle",
        "text_en": "Ensures nutrient availability throughout the cycle",
        "detail": "Stimule la croissance végétative et le développement racinaire pour une plante toujours plus active.",
        "detail_en": "Stimulates vegetative growth and root development for an ever more active plant.",
        "marketing_claim": true
      },
      {
        "text": "Optimiser l'absorption de l'azote grâce à l'apport en souffre et en magnésium",
        "text_en": "Optimises nitrogen uptake thanks to the supply of sulphur and magnesium",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : MPPA",
        "text_en": "Technology / feature: MPPA",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : TOP-PHOS",
        "text_en": "Technology / feature: TOP-PHOS",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Engrais de fond doté des technologies MPPA et TOP-PHOS favorisant l'assimilation des divers éléments indispensables pour la nutrition de la plante",
    "tagline_en": "Basal fertiliser with MPPA and TOP-PHOS technologies that promote uptake of the various elements essential to plant nutrition",
    "description_fr": "Le Bioactyl Superbe est engrais de fond granulé, riche en potassium. Tous les éléments nutritifs qui le compose sont protégés par la technologie \"MPPA\", dans le but d'assurer une grande disponibilité à la plante pour une nutrition au plus près des besoins des cultures.",
    "description_en": "Bioactyl Superbe is a granular basal fertiliser rich in potassium. All the nutrients it contains are protected by the \"MPPA\" technology to ensure high availability to the plant, for nutrition that closely matches crop needs.",
    "image_files": [],
    "image_files_expected": [
      "images/bioactyl-npk-8-10-22_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/10/bioactyl-superbe-mppa-duo-50kg-min.png",
      "https://timacagro.dz/app/uploads/sites/30/2025/10/bioactyl-superbe-mppa-duo-50kg-min-scaled.png"
    ],
    "image_resolution_px": "3151x4009",
    "image_label_text": "BIOACTYL SUPERBE MPPA DUO – TOP-PHOS inside – 50 KG",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/bioactyl-npk-8-10-22/",
    "country_source": "Algeria",
    "wp_post_id": 258,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (product name)",
      "formulation": "website (product name)",
      "growth_stage": "website (Détails text / tagline)",
      "range_name": "Name 'MPPA DUO' printed on the packshot label; not called a gamme on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [
      {
        "field": "name",
        "website_value": "BIOACTYL NPK 8-10-22",
        "other_value": "Bioactyl Superbe (Détails text) / BIOACTYL SUPERBE MPPA DUO (packshot)",
        "other_source": "website Détails text + packshot label",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "BIOACTYL NPK 8-10-22",
        "reason": "page title kept"
      }
    ],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "fertileader-469",
    "name": "FERTILEADER 469",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "FERTILEADER",
    "category": "Biostimulant",
    "subcategory": "Fertirrigation liquide",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Fertirrigation liquide",
    "composition": [
      {
        "element": "seaweed and plant extracts",
        "value": null,
        "unit": null,
        "form": "SEACTIV complex",
        "note": "no value",
        "source": "website"
      }
    ],
    "packaging": [],
    "use_type": "foliar",
    "use_type_raw": "Fertirrigation liquide",
    "target_crops": [
      "Pomme de terre",
      "Tomates",
      "Raisin",
      "Pêche",
      "Fraise",
      "Aubergine"
    ],
    "target_crops_en": [
      "Potato",
      "Tomato",
      "Grape",
      "Peach",
      "Strawberry",
      "Aubergine"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Meilleure résistance aux stress",
        "text_en": "Better stress resistance",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Stimulation de la photosynthèse et du transfert des nutriments",
        "text_en": "Stimulates photosynthesis and nutrient transfer",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Amélioration qualitative et quantitative des récoltes",
        "text_en": "Improves harvest quality and quantity",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : SEACTIV",
        "text_en": "Technology / feature: SEACTIV",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Biostimulant foliaire, à base d'extraits d'algues et de végétaux",
    "tagline_en": "Foliar biostimulant based on seaweed and plant extracts",
    "description_fr": "Le FERTILEADER 469 est un biostimulant foliaire doté du complexe SEACTIV. Il participe activement à la physiologie de la plante (transport des éléments minéraux dans la sève).",
    "description_en": "FERTILEADER 469 is a foliar biostimulant containing the SEACTIV complex. It plays an active part in plant physiology (transport of mineral elements in the sap).",
    "image_files": [],
    "image_files_expected": [
      "images/fertileader-469_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader_kaleo_10l.png"
    ],
    "image_resolution_px": "403x619",
    "image_label_text": "FERTILEADER® Kaleo – 10L (packshot shows the name 'Kaleo', not '469')",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "country_source": "Algeria",
    "wp_post_id": 1007,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Site text (FERTILEADER MAGICAL page) refers to 'toute la gamme foliaire FERTILEADER®'",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [
      {
        "field": "use_type",
        "website_value": "Fertirrigation liquide (listing card label)",
        "other_value": "Biostimulant foliaire (product page tagline and Détails text)",
        "other_source": "website product page",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "foliar",
        "reason": "product text says foliar twice; no PDF to arbitrate"
      },
      {
        "field": "name",
        "website_value": "FERTILEADER 469",
        "other_value": "FERTILEADER Kaleo 10L",
        "other_source": "packshot label image (fertileader_kaleo_10l.png)",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "FERTILEADER 469",
        "reason": "page name kept"
      },
      {
        "field": "packaging",
        "website_value": null,
        "other_value": "10L",
        "other_source": "packshot label image",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": null,
        "reason": "no packaging listed on the page; label shows a different product name"
      }
    ],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "maxifruit",
    "name": "MAXIFRUIT",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": null,
    "category": "Biostimulant",
    "subcategory": "Liquide foliaire",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Liquide foliaire",
    "composition": [
      {
        "element": "seaweed extracts",
        "value": null,
        "unit": null,
        "form": null,
        "note": "'extraits d'algues' mentioned (no value)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 10.0,
        "unit": "L",
        "container": "Bidon",
        "container_en": "jerrycan",
        "size_raw": "Bidon 10 l"
      }
    ],
    "use_type": "foliar",
    "use_type_raw": "Liquide foliaire",
    "target_crops": [
      "Raisin",
      "Amandes",
      "Cerises"
    ],
    "target_crops_en": [
      "Grape",
      "Almond",
      "Cherry"
    ],
    "growth_stage": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "dose": [],
    "technology_claims": [
      {
        "text": "Apporte un effet Anti-stress grâce aux extraits d'algues",
        "text_en": "Provides an anti-stress effect thanks to seaweed extracts",
        "detail": "- Soutien naturel de la plante quelles que soient les voies de fructification. - Une action d'accompagnement de la plante jusqu'au grossissement des fruits.",
        "detail_en": "- Natural support for the plant whatever the fruiting pathway. - Accompanies the plant through to fruit sizing.",
        "marketing_claim": true
      },
      {
        "text": "Stimule la synthèse des hormones nécessaires à la fleuraison",
        "text_en": "Stimulates synthesis of the hormones needed for flowering",
        "detail": "- Plantes dont les fleurs nécessitent une fécondation. - Plantes dont les fleurs se développent par parthénocarpie.",
        "detail_en": "- Plants whose flowers require fertilisation. - Plants whose flowers develop by parthenocarpy.",
        "marketing_claim": true
      },
      {
        "text": "Augmentation du nombre de fruits grâce à une meilleure fécondation",
        "text_en": "More fruit thanks to better fertilisation",
        "detail": "- Une récolte de choix sans retard de maturité. - Des fruits homogènes. - Des grappes plus longues et plus aérées.",
        "detail_en": "- A premium harvest without delayed ripening. - Uniform fruit. - Longer, more open bunches.",
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": [
      "Homologué en Algérie (registered in Algeria) – registration number not given",
      "Breveté dans le monde (patented worldwide)"
    ],
    "tagline_fr": "Assurer une production en qualité et quantité",
    "tagline_en": "Ensure production in both quality and quantity",
    "description_fr": "Maxifruit est un biostimulant liquide homologué en Algérie et breveté dans le monde. Cette solution s'applique via voie  foliaire pour une optimisation de la floraison et de la fructification.",
    "description_en": "Maxifruit is a liquid biostimulant registered in Algeria and patented worldwide. It is applied by foliar spray to optimise flowering and fruit set.",
    "image_files": [],
    "image_files_expected": [
      "images/maxifruit_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/09/maxifruit-10l.png"
    ],
    "image_resolution_px": "1563x1563",
    "image_label_text": "Maxifruit (no analysis or volume printed on visible label)",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://api.roullier.com/web-product/file/1X/leaflet%20Maxifruit.pdf",
    "pdf_status": "failed (HTTP 404)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/maxifruit/",
    "country_source": "Algeria",
    "wp_post_id": 307,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "growth_stage": "website (Détails text / tagline)",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)",
      "certifications": "website (Détails text)"
    },
    "conflicts": [],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "fertileader-magical",
    "name": "FERTILEADER MAGICAL",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "FERTILEADER",
    "category": "Biostimulant",
    "subcategory": "Liquide foliaire",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Liquide foliaire",
    "composition": [
      {
        "element": "CaO",
        "value": null,
        "unit": null,
        "form": null,
        "note": "'riche en calcium' (no value; element expressed as Ca in text)",
        "source": "website"
      },
      {
        "element": "seaweed extracts",
        "value": null,
        "unit": null,
        "form": "SEACTIV® complex",
        "note": "no value",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 10.0,
        "unit": "L",
        "container": "Bidon",
        "container_en": "jerrycan",
        "size_raw": "Bidon 10 l"
      }
    ],
    "use_type": "foliar",
    "use_type_raw": "Liquide foliaire",
    "target_crops": [
      "Tomates",
      "Raisin",
      "Pêche",
      "Pomme",
      "Pastèque"
    ],
    "target_crops_en": [
      "Tomato",
      "Grape",
      "Peach",
      "Apple",
      "Watermelon"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Absorption des nutriments",
        "text_en": "Nutrient uptake",
        "detail": "Un effet pompe pour une meilleure assimilation des unités fertilisantes et de l'eau.",
        "detail_en": "A pump effect for better uptake of fertiliser units and water.",
        "marketing_claim": true
      },
      {
        "text": "Une correction des carences en Calcium en améliorant la qualité et la quantité des récoltes",
        "text_en": "Corrects calcium deficiencies, improving harvest quality and quantity",
        "detail": "Apport d'une fraction de calcium directement assimilable par la plante, pour augmenter les qualités organoleptiques des fruits ainsi que leur conservation.",
        "detail_en": "Supplies a calcium fraction the plant can take up directly, improving fruit taste qualities and shelf life.",
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : SEACTIV®",
        "text_en": "Technology / feature: SEACTIV®",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": [
      "Complexe SEACTIV® homologué en tant qu'agent nutritionnel à base d'algues (SEACTIV® complex registered as a seaweed-based nutritional agent; registration number not given)"
    ],
    "tagline_fr": "Pour une meilleure qualité de production",
    "tagline_en": "For better production quality",
    "description_fr": "FERTILEADER Magical est un biostimulant foliaire riche en calcium. Le complexe SEACTIV® homologué en tant qu’agent nutritionnel à base d’algues constitue le principe actif présent dans toute la gamme foliaire FERTILEADER®.",
    "description_en": "FERTILEADER Magical is a calcium-rich foliar biostimulant. The SEACTIV® complex, registered as a seaweed-based nutritional agent, is the active ingredient found throughout the FERTILEADER® foliar range.",
    "image_files": [],
    "image_files_expected": [
      "images/fertileader-magical_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader-magical.png"
    ],
    "image_resolution_px": "403x619",
    "image_label_text": "FERTILEADER® Magical – 10L",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
    "country_source": "Algeria",
    "wp_post_id": 289,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Site text refers to 'toute la gamme foliaire FERTILEADER®'",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)",
      "certifications": "website (Détails text)"
    },
    "conflicts": [],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "fertileader-954",
    "name": "FERTILEADER 954",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "FERTILEADER",
    "category": "Biostimulant",
    "subcategory": "Liquide foliaire",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Liquide foliaire",
    "composition": [
      {
        "element": "seaweed and plant extracts",
        "value": null,
        "unit": null,
        "form": "SEACTIV complex",
        "note": "no value",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 10.0,
        "unit": "L",
        "container": "Bidon",
        "container_en": "jerrycan",
        "size_raw": "Bidon 10 l"
      }
    ],
    "use_type": "foliar",
    "use_type_raw": "Liquide foliaire",
    "target_crops": [
      "Melon",
      "Amandes",
      "Raisin",
      "Poivrons",
      "Fraise"
    ],
    "target_crops_en": [
      "Melon",
      "Almond",
      "Grape",
      "Sweet pepper",
      "Strawberry"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Stimulation de la photosynthèse et du transfert des nutriments",
        "text_en": "Stimulates photosynthesis and nutrient transfer",
        "detail": "Un effet pompe pour une meilleure assimilation des unités fertilisantes (NPK) et de l'eau.",
        "detail_en": "A pump effect for better uptake of fertiliser units (NPK) and water.",
        "marketing_claim": true
      },
      {
        "text": "Meilleure résistance aux stress",
        "text_en": "Better stress resistance",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Amélioration qualitative et quantitative des récoltes",
        "text_en": "Improves harvest quality and quantity",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : SEACTIV",
        "text_en": "Technology / feature: SEACTIV",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Biostimulant foliaire à base d'extraits d'algues et de végétaux",
    "tagline_en": "Foliar biostimulant based on seaweed and plant extracts",
    "description_fr": "Le FERTILEADER 954 est un biostimulant foliaire doté du complexe SEACTIV. Il participe activement à la physiologie de la plante (transport des éléments minéraux dans la sève).",
    "description_en": "FERTILEADER 954 is a foliar biostimulant containing the SEACTIV complex. It plays an active part in plant physiology (transport of mineral elements in the sap).",
    "image_files": [],
    "image_files_expected": [
      "images/fertileader-954_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader-vital.png"
    ],
    "image_resolution_px": "403x619",
    "image_label_text": "FERTILEADER® Vital – 10L (packshot shows the name 'Vital', not '954')",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
    "country_source": "Algeria",
    "wp_post_id": 285,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Site text refers to 'toute la gamme foliaire FERTILEADER®'",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [
      {
        "field": "name",
        "website_value": "FERTILEADER 954",
        "other_value": "FERTILEADER Vital 10L",
        "other_source": "packshot label image (fertileader-vital.png)",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "FERTILEADER 954",
        "reason": "page name kept"
      }
    ],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "fertiactyl-gzb",
    "name": "FERTIACTYL GZB",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "FERTIACTYL",
    "category": "Biostimulant",
    "subcategory": "Fertirrigation liquide",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Fertirrigation liquide",
    "composition": [
      {
        "element": "seaweed extracts",
        "value": null,
        "unit": null,
        "form": null,
        "note": "no value",
        "source": "website"
      },
      {
        "element": "humic and fulvic acids",
        "value": null,
        "unit": null,
        "form": null,
        "note": "no value",
        "source": "website"
      },
      {
        "element": "amino acids",
        "value": null,
        "unit": null,
        "form": null,
        "note": "mentioned in tagline (no value)",
        "source": "website"
      },
      {
        "element": "mineral elements",
        "value": null,
        "unit": null,
        "form": null,
        "note": "no value",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 10.0,
        "unit": "L",
        "container": "Bidon",
        "container_en": "jerrycan",
        "size_raw": "Bidon 10 l"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation liquide",
    "target_crops": [
      "Fraise",
      "Pomme de terre",
      "Céréales"
    ],
    "target_crops_en": [
      "Strawberry",
      "Potato",
      "Cereals"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Stimule la croissance racinaire",
        "text_en": "Stimulates root growth",
        "detail": "Stimule le développement du système racinaire grâce au complexe FERTIACTYL, pour une meilleure exploration du sol ainsi que ses réserves.",
        "detail_en": "Stimulates root-system development thanks to the FERTIACTYL complex, for better exploration of the soil and its reserves.",
        "marketing_claim": true
      },
      {
        "text": "Active le processus de photosynthèse chez la plante.",
        "text_en": "Activates photosynthesis in the plant.",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Augmente la résistance aux stress abiotiques",
        "text_en": "Increases resistance to abiotic stress",
        "detail": "Une tolérance accrue aux stress climatiques, défavorables au bon développement de la plante.",
        "detail_en": "Greater tolerance of climatic stresses that hinder healthy plant development.",
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : FERTIACTYL complex",
        "text_en": "Technology / feature: FERTIACTYL complex",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Technologie dotée d'effets anti-stress et d'acides aminés qui facilitent l'adaptation aux nouvelles conditions pédoclimatiques",
    "tagline_en": "Technology with anti-stress effects and amino acids that help the plant adapt to new soil and climate conditions",
    "description_fr": "Le FERTIACTYL GZ B est un biostimulant racinaire, à base d'extraits d'algues, d'acides humiques et fulviques ainsi que d'éléments minéraux. Il limite les arrêts de croissance pour un développement sécurisé et continu en renforçant l'activité physiologique de la plante.",
    "description_en": "FERTIACTYL GZ B is a root biostimulant based on seaweed extracts, humic and fulvic acids and mineral elements. It limits growth stoppages for secure, continuous development by strengthening the plant's physiological activity.",
    "image_files": [],
    "image_files_expected": [
      "images/fertiactyl-gzb_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/07/fertiactyl_gz.png"
    ],
    "image_resolution_px": "688x1080",
    "image_label_text": "FERTIACTYL® GZ – 10L",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-gzb/",
    "country_source": "Algeria",
    "wp_post_id": 280,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Inferred from product-name prefix and the 'complexe FERTIACTYL' mentioned on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "fertiactyl-green-extreme",
    "name": "FERTIACTYL Green Extrême",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": "FERTIACTYL",
    "category": "Biostimulant",
    "subcategory": "Fertirrigation liquide",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Fertirrigation liquide",
    "composition": [
      {
        "element": "Fe",
        "value": null,
        "unit": null,
        "form": "EDDHA chelate",
        "note": "no value",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 5.0,
        "unit": "kg",
        "container": "Seau",
        "container_en": "bucket",
        "size_raw": "Seau 5 kg"
      }
    ],
    "use_type": "fertigation",
    "use_type_raw": "Fertirrigation liquide",
    "target_crops": [
      "Abricot",
      "Pomme"
    ],
    "target_crops_en": [
      "Apricot",
      "Apple"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Stimule la croissance et le développement du système racinaire",
        "text_en": "Stimulates growth and development of the root system",
        "detail": "Grâce au complexe FERTIACTYL, le Green Extrême stimule la croissance et le développement du système racinaire de la plante par une meilleure absorption et assimilation des oligo-éléments.",
        "detail_en": "Thanks to the FERTIACTYL complex, Green Extrême stimulates root growth and development through better uptake and assimilation of trace elements.",
        "marketing_claim": true
      },
      {
        "text": "Stimuler l'activité photosynthétique de la plante",
        "text_en": "Stimulates the plant's photosynthetic activity",
        "detail": "Le Green Extrême stimule l'activité photosynthétique de la plante en limitant les arrêts de croissance.",
        "detail_en": "Green Extrême stimulates photosynthetic activity by limiting growth stoppages.",
        "marketing_claim": true
      },
      {
        "text": "Favoriser la floraison et la mise en réserve",
        "text_en": "Promotes flowering and reserve build-up",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : FERTIACTYL complex",
        "text_en": "Technology / feature: FERTIACTYL complex",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : EDDHA chelation",
        "text_en": "Technology / feature: EDDHA chelation",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Correcteur des carences en Fer",
    "tagline_en": "Iron deficiency corrector",
    "description_fr": "Grâce à la forme chélatée avec l'EDDHA, sélectif du Fer et dont le complexe n'est détruit par le pH, le Fertiactyl Green Extrême met à la disposition de la plante le Fer nécessaire pour son métabolisme. Il permet également de corriger les carences féeriques avérées sur les cultures.",
    "description_en": "Thanks to its EDDHA-chelated form, which is iron-selective and whose complex is not destroyed by pH, Fertiactyl Green Extrême supplies the plant with the iron it needs for its metabolism. It also corrects established iron deficiencies in crops.",
    "image_files": [],
    "image_files_expected": [
      "images/fertiactyl-green-extreme_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/08/fertiactyl20green20extreme_box.png"
    ],
    "image_resolution_px": "2560x1545",
    "image_label_text": "FERTIACTYL GREEN EXTREME – box printed '2 x 12,5 KG'",
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-green-extreme/",
    "country_source": "Algeria",
    "wp_post_id": 278,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "range_name": "Inferred from product-name prefix and the 'complexe FERTIACTYL' mentioned on the site",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [
      {
        "field": "packaging",
        "website_value": "Seau 5 kg",
        "other_value": "2 x 12,5 kg (box)",
        "other_source": "packshot label image (fertiactyl20green20extreme_box.png)",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "Seau 5 kg",
        "reason": "page text kept; image may be from another market"
      },
      {
        "field": "physical_form",
        "website_value": "Fertirrigation liquide (application format)",
        "other_value": "sold by weight (Seau 5 kg / box 2 x 12,5 kg)",
        "other_source": "website packaging + packshot",
        "pdf_value": null,
        "pdf_page": null,
        "main_value_chosen": "liquid",
        "reason": "kept the site's format label; form not stated explicitly"
      }
    ],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  },
  {
    "id": "eurofit-max",
    "name": "EUROFIT MAX",
    "brand": "TIMAC AGRO",
    "manufacturer": null,
    "origin": "unknown",
    "range_name": null,
    "category": "Biostimulant",
    "subcategory": "Liquide foliaire",
    "formulation": null,
    "physical_form": "liquid",
    "physical_form_raw": "Liquide foliaire",
    "composition": [
      {
        "element": "N",
        "value": null,
        "unit": null,
        "form": null,
        "note": "mentioned (no value)",
        "source": "website"
      },
      {
        "element": "P2O5",
        "value": null,
        "unit": null,
        "form": null,
        "note": "'P' mentioned (no value)",
        "source": "website"
      },
      {
        "element": "Mn",
        "value": null,
        "unit": null,
        "form": null,
        "note": "mentioned (no value)",
        "source": "website"
      },
      {
        "element": "Zn",
        "value": null,
        "unit": null,
        "form": null,
        "note": "mentioned (no value)",
        "source": "website"
      }
    ],
    "packaging": [
      {
        "size": 10.0,
        "unit": "L",
        "container": "Bidon",
        "container_en": "jerrycan",
        "size_raw": "Bidon 10 l"
      }
    ],
    "use_type": "foliar",
    "use_type_raw": "Liquide foliaire",
    "target_crops": [
      "Poivrons",
      "Abricot",
      "Poire"
    ],
    "target_crops_en": [
      "Sweet pepper",
      "Apricot",
      "Pear"
    ],
    "growth_stage": null,
    "dose": [],
    "technology_claims": [
      {
        "text": "Renforce les systèmes de défense",
        "text_en": "Strengthens defence systems",
        "detail": "L'Eurofit max est composé de 3 complexes organiques et minéraux ayant des propriétés complémentaires pour stimuler le processus de défense de la plante : 1. Complexe éliciteur : Il amplifie le message reçu par la plante et permet le déclenchement du processus biochimique du système de défense de la plante. 2. Complexe signal : Il stimule la fabrication des molécules signales. 3. Complexe minéral : Action du P, Mn et Zn dans la production d'énergie pour la plante.",
        "detail_en": "Eurofit Max consists of 3 organic and mineral complexes with complementary properties that stimulate the plant's defence process: 1. Elicitor complex: amplifies the message received by the plant and triggers the biochemical process of its defence system. 2. Signal complex: stimulates production of signalling molecules. 3. Mineral complex: action of P, Mn and Zn in the plant's energy production.",
        "marketing_claim": true
      },
      {
        "text": "Stimule la croissance racinaire",
        "text_en": "Stimulates root growth",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Assure une nutrition adéquate en phosphore et en OE",
        "text_en": "Ensures adequate phosphorus and trace-element (OE) nutrition",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : Complexe éliciteur",
        "text_en": "Technology / feature: Complexe éliciteur",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : Complexe signal",
        "text_en": "Technology / feature: Complexe signal",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      },
      {
        "text": "Technologie / spécificité : Complexe minéral",
        "text_en": "Technology / feature: Complexe minéral",
        "detail": null,
        "detail_en": null,
        "marketing_claim": true
      }
    ],
    "compatibility_notes": null,
    "safety_notes": null,
    "certifications": null,
    "tagline_fr": "Un complexe stimulateur des défenses naturelles de la plante",
    "tagline_en": "A complex that stimulates the plant's natural defences",
    "description_fr": "L'Eurofit Max est un biostimulant foliaire qui prévient contre les agressions biotiques et abiotiques. Grâce à sa composition combinée (partie minérale et complexe d'origine végétale), il offre à la plante les éléments minéraux (N.P) et les oligo-éléments pour prévenir les carences.",
    "description_en": "Eurofit Max is a foliar biostimulant that protects against biotic and abiotic stresses. Thanks to its combined composition (a mineral part and a plant-derived complex), it provides the plant with mineral elements (N, P) and trace elements to prevent deficiencies.",
    "image_files": [],
    "image_files_expected": [
      "images/eurofit-max_1.png"
    ],
    "image_urls": [
      "https://timacagro.dz/app/uploads/sites/30/2025/08/eurofit-max.png"
    ],
    "image_resolution_px": "403x619",
    "image_label_text": null,
    "image_source": "website",
    "image_status": "failed",
    "image_status_note": "Original not saved: this environment cannot download from timacagro.dz. Run download_images.ps1 (Windows) or download_images.sh to fetch it to image_files_expected.",
    "pdf_url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
    "pdf_status": "failed (SharePoint requires Roullier Microsoft sign-in)",
    "source_url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/eurofit-max/",
    "country_source": "Algeria",
    "wp_post_id": 274,
    "found_in": "website_only",
    "field_sources": {
      "name": "website (h1)",
      "category": "website (breadcrumb / nutrition_type)",
      "subcategory": "website (application_format)",
      "description_fr": "website (Détails tab)",
      "description_en": "translation of description_fr",
      "packaging": "website (Détails > Packaging; commercial_packaging taxonomy)",
      "target_crops": "website (Principales cultures; crop taxonomy)",
      "technology_claims": "website (bullets + Avantages du produit tab)",
      "composition": "website (text mentions only, no values)",
      "pdf_url": "website (Documents tab)",
      "image_urls": "website (product gallery / og:image / store API)",
      "physical_form": "website (application_format label)",
      "use_type": "website (application_format label / product text)"
    },
    "conflicts": [],
    "low_confidence": false,
    "low_confidence_fields": [],
    "scraped_at": "2026-12-08"
  }
]
```

---

## 3. crop_programmes.json

```json
[
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": "Sols pauvres en humus à pH élevé (humus-poor, high-pH soils)",
    "growth_stage": null,
    "product_id": "timasprint",
    "product_name": "TIMASPRINT",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/timasprint/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pêche",
    "crop_en": "Peach",
    "region_or_condition": "Sols pauvres en humus à pH élevé (humus-poor, high-pH soils)",
    "growth_stage": null,
    "product_id": "timasprint",
    "product_name": "TIMASPRINT",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/timasprint/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme",
    "crop_en": "Apple",
    "region_or_condition": "Sols pauvres en humus à pH élevé (humus-poor, high-pH soils)",
    "growth_stage": null,
    "product_id": "timasprint",
    "product_name": "TIMASPRINT",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/timasprint/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Céréales",
    "crop_en": "Cereals",
    "region_or_condition": "Sols pauvres en humus à pH élevé (humus-poor, high-pH soils)",
    "growth_stage": null,
    "product_id": "timasprint",
    "product_name": "TIMASPRINT",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/ble/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/timasprint/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Tomates",
    "crop_en": "Tomato",
    "region_or_condition": null,
    "growth_stage": "Tout le cycle de production (whole production cycle)",
    "product_id": "ksc-sulfacid",
    "product_name": "KSC SULFACID",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Tout le cycle de production (whole production cycle)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/tomates/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-sulfacid/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pêche",
    "crop_en": "Peach",
    "region_or_condition": null,
    "growth_stage": "Tout le cycle de production (whole production cycle)",
    "product_id": "ksc-sulfacid",
    "product_name": "KSC SULFACID",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Tout le cycle de production (whole production cycle)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-sulfacid/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Abricot",
    "crop_en": "Apricot",
    "region_or_condition": null,
    "growth_stage": "Tout le cycle de production (whole production cycle)",
    "product_id": "ksc-sulfacid",
    "product_name": "KSC SULFACID",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Tout le cycle de production (whole production cycle)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-sulfacid/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Melon",
    "crop_en": "Melon",
    "region_or_condition": null,
    "growth_stage": "Tout le cycle de production (whole production cycle)",
    "product_id": "ksc-sulfacid",
    "product_name": "KSC SULFACID",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Tout le cycle de production (whole production cycle)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-sulfacid/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Salade",
    "crop_en": "Lettuce",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-mix",
    "product_name": "KSC MIX",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Orange",
    "crop_en": "Orange",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-mix",
    "product_name": "KSC MIX",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/fruits/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Tomates",
    "crop_en": "Tomato",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-mix",
    "product_name": "KSC MIX",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/tomates/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Abricot",
    "crop_en": "Apricot",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-mix",
    "product_name": "KSC MIX",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Fraise",
    "crop_en": "Strawberry",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-mix",
    "product_name": "KSC MIX",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Melon",
    "crop_en": "Melon",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-mix",
    "product_name": "KSC MIX",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme",
    "crop_en": "Apple",
    "region_or_condition": null,
    "growth_stage": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "product_id": "ksc-iii",
    "product_name": "KSC III",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme de terre",
    "crop_en": "Potato",
    "region_or_condition": null,
    "growth_stage": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "product_id": "ksc-iii",
    "product_name": "KSC III",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pêche",
    "crop_en": "Peach",
    "region_or_condition": null,
    "growth_stage": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "product_id": "ksc-iii",
    "product_name": "KSC III",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poire",
    "crop_en": "Pear",
    "region_or_condition": null,
    "growth_stage": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "product_id": "ksc-iii",
    "product_name": "KSC III",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poivrons",
    "crop_en": "Sweet pepper",
    "region_or_condition": null,
    "growth_stage": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "product_id": "ksc-iii",
    "product_name": "KSC III",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Grossissement et maturation des fruits (fruit sizing and ripening)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Abricot",
    "crop_en": "Apricot",
    "region_or_condition": null,
    "growth_stage": "Croissance végétative (vegetative growth)",
    "product_id": "ksc-ii",
    "product_name": "KSC II",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Croissance végétative (vegetative growth)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-ii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poire",
    "crop_en": "Pear",
    "region_or_condition": null,
    "growth_stage": "Croissance végétative (vegetative growth)",
    "product_id": "ksc-ii",
    "product_name": "KSC II",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Croissance végétative (vegetative growth)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-ii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Fraise",
    "crop_en": "Strawberry",
    "region_or_condition": null,
    "growth_stage": "Croissance végétative (vegetative growth)",
    "product_id": "ksc-ii",
    "product_name": "KSC II",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Croissance végétative (vegetative growth)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-ii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Concombre",
    "crop_en": "Cucumber",
    "region_or_condition": null,
    "growth_stage": "Croissance végétative (vegetative growth)",
    "product_id": "ksc-ii",
    "product_name": "KSC II",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": "Croissance végétative (vegetative growth)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-ii/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Tomates",
    "crop_en": "Tomato",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-i",
    "product_name": "KSC I",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/tomates/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-i/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Abricot",
    "crop_en": "Apricot",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-i",
    "product_name": "KSC I",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-i/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poivrons",
    "crop_en": "Sweet pepper",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-i",
    "product_name": "KSC I",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-i/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Melon",
    "crop_en": "Melon",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "ksc-i",
    "product_name": "KSC I",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-i/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme de terre",
    "crop_en": "Potato",
    "region_or_condition": "Sols neutres et basiques (neutral and alkaline soils)",
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "fosfactyl",
    "product_name": "FOSFACTYL",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/fosfactyl/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": "Sols neutres et basiques (neutral and alkaline soils)",
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "fosfactyl",
    "product_name": "FOSFACTYL",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/fosfactyl/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Céréales",
    "crop_en": "Cereals",
    "region_or_condition": "Sols neutres et basiques (neutral and alkaline soils)",
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "fosfactyl",
    "product_name": "FOSFACTYL",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/ble/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/fosfactyl/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme de terre",
    "crop_en": "Potato",
    "region_or_condition": null,
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "d-coder-superbe-6-8-18",
    "product_name": "D-Coder Superbe 6-8-18",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/d-coder-superbe-6-8-18/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": null,
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "d-coder-superbe-6-8-18",
    "product_name": "D-Coder Superbe 6-8-18",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/d-coder-superbe-6-8-18/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pêche",
    "crop_en": "Peach",
    "region_or_condition": null,
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "d-coder-superbe-6-8-18",
    "product_name": "D-Coder Superbe 6-8-18",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/d-coder-superbe-6-8-18/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Olive",
    "crop_en": "Olive",
    "region_or_condition": null,
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "d-coder-superbe-6-8-18",
    "product_name": "D-Coder Superbe 6-8-18",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/d-coder-superbe-6-8-18/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme de terre",
    "crop_en": "Potato",
    "region_or_condition": null,
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "bioactyl-npk-8-10-22",
    "product_name": "BIOACTYL NPK 8-10-22",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/bioactyl-npk-8-10-22/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Tomates",
    "crop_en": "Tomato",
    "region_or_condition": null,
    "growth_stage": "Fumure de fond (basal application)",
    "product_id": "bioactyl-npk-8-10-22",
    "product_name": "BIOACTYL NPK 8-10-22",
    "dose_value": null,
    "dose_unit": null,
    "method": "soil",
    "timing": "Fumure de fond (basal application)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/tomates/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/bioactyl-npk-8-10-22/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme de terre",
    "crop_en": "Potato",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-469",
    "product_name": "FERTILEADER 469",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Tomates",
    "crop_en": "Tomato",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-469",
    "product_name": "FERTILEADER 469",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/tomates/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-469",
    "product_name": "FERTILEADER 469",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pêche",
    "crop_en": "Peach",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-469",
    "product_name": "FERTILEADER 469",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Fraise",
    "crop_en": "Strawberry",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-469",
    "product_name": "FERTILEADER 469",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Aubergine",
    "crop_en": "Aubergine",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-469",
    "product_name": "FERTILEADER 469",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": null,
    "growth_stage": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "product_id": "maxifruit",
    "product_name": "MAXIFRUIT",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/maxifruit/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Amandes",
    "crop_en": "Almond",
    "region_or_condition": null,
    "growth_stage": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "product_id": "maxifruit",
    "product_name": "MAXIFRUIT",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/maxifruit/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Cerises",
    "crop_en": "Cherry",
    "region_or_condition": null,
    "growth_stage": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "product_id": "maxifruit",
    "product_name": "MAXIFRUIT",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": "Floraison et fructification, jusqu'au grossissement des fruits (flowering and fruit set, through fruit sizing)",
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/maxifruit/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Tomates",
    "crop_en": "Tomato",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-magical",
    "product_name": "FERTILEADER MAGICAL",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/tomates/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-magical",
    "product_name": "FERTILEADER MAGICAL",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pêche",
    "crop_en": "Peach",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-magical",
    "product_name": "FERTILEADER MAGICAL",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme",
    "crop_en": "Apple",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-magical",
    "product_name": "FERTILEADER MAGICAL",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pastèque",
    "crop_en": "Watermelon",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-magical",
    "product_name": "FERTILEADER MAGICAL",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Melon",
    "crop_en": "Melon",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-954",
    "product_name": "FERTILEADER 954",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Amandes",
    "crop_en": "Almond",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-954",
    "product_name": "FERTILEADER 954",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Raisin",
    "crop_en": "Grape",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-954",
    "product_name": "FERTILEADER 954",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poivrons",
    "crop_en": "Sweet pepper",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-954",
    "product_name": "FERTILEADER 954",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Fraise",
    "crop_en": "Strawberry",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertileader-954",
    "product_name": "FERTILEADER 954",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Fraise",
    "crop_en": "Strawberry",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertiactyl-gzb",
    "product_name": "FERTIACTYL GZB",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-gzb/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme de terre",
    "crop_en": "Potato",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertiactyl-gzb",
    "product_name": "FERTIACTYL GZB",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-gzb/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Céréales",
    "crop_en": "Cereals",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "fertiactyl-gzb",
    "product_name": "FERTIACTYL GZB",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": "https://timacagro.dz/cultures/ble/",
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-gzb/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Abricot",
    "crop_en": "Apricot",
    "region_or_condition": "Carences en fer avérées (established iron deficiency)",
    "growth_stage": null,
    "product_id": "fertiactyl-green-extreme",
    "product_name": "FERTIACTYL Green Extrême",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-green-extreme/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Pomme",
    "crop_en": "Apple",
    "region_or_condition": "Carences en fer avérées (established iron deficiency)",
    "growth_stage": null,
    "product_id": "fertiactyl-green-extreme",
    "product_name": "FERTIACTYL Green Extrême",
    "dose_value": null,
    "dose_unit": null,
    "method": "fertigation",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-green-extreme/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poivrons",
    "crop_en": "Sweet pepper",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "eurofit-max",
    "product_name": "EUROFIT MAX",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/eurofit-max/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Abricot",
    "crop_en": "Apricot",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "eurofit-max",
    "product_name": "EUROFIT MAX",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/eurofit-max/",
    "scraped_at": "2026-12-08"
  },
  {
    "crop": "Poire",
    "crop_en": "Pear",
    "region_or_condition": null,
    "growth_stage": null,
    "product_id": "eurofit-max",
    "product_name": "EUROFIT MAX",
    "dose_value": null,
    "dose_unit": null,
    "method": "foliar",
    "timing": null,
    "recommendation_type": "main crop listed on product page (no dose published)",
    "crop_page": null,
    "source": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/eurofit-max/",
    "scraped_at": "2026-12-08"
  }
]
```

---

## 4. sources/crawl_index.json

```json
{
  "scraped_at": "2026-12-08",
  "pages": [
    {
      "url": "https://timacagro.dz/",
      "status": 200,
      "note": "home"
    },
    {
      "url": "https://timacagro.dz/sitemap/",
      "status": 200,
      "note": "HTML sitemap"
    },
    {
      "url": "https://timacagro.dz/sitemap_index.xml",
      "status": 200,
      "note": "XML sitemap index"
    },
    {
      "url": "https://timacagro.dz/product-sitemap1.xml",
      "status": 200,
      "note": "16 product URLs"
    },
    {
      "url": "https://timacagro.dz/crop-sitemap1.xml",
      "status": 200,
      "note": "crop pages"
    },
    {
      "url": "https://timacagro.dz/nutrition_type-sitemap1.xml",
      "status": 200,
      "note": "Fertilisant / Biostimulant"
    },
    {
      "url": "https://timacagro.dz/nutrition-sitemap1.xml",
      "status": 200,
      "note": "Nutrition végétale"
    },
    {
      "url": "https://timacagro.dz/produits/",
      "status": 200,
      "note": "listing: 16 products, no pagination; filters by type, format, packaging, crop"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/",
      "status": 200,
      "note": "listing: 16 products"
    },
    {
      "url": "https://timacagro.dz/products/nutrition-vegetale/",
      "status": 200,
      "note": "listing: 16 products"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/",
      "status": 200,
      "note": "category"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/",
      "status": 200,
      "note": "category"
    },
    {
      "url": "https://timacagro.dz/cultures/",
      "status": 200,
      "note": "3 crop tiles: Céréales, Agrumes, Tomates"
    },
    {
      "url": "https://timacagro.dz/cultures/ble/",
      "status": 200,
      "note": "generic content, no programme"
    },
    {
      "url": "https://timacagro.dz/cultures/fruits/",
      "status": 200,
      "note": "generic content, no programme"
    },
    {
      "url": "https://timacagro.dz/cultures/tomates/",
      "status": 200,
      "note": "generic content, no programme"
    },
    {
      "url": "https://timacagro.dz/wp-json/wp/v2/product?per_page=100",
      "status": 200,
      "note": "32 items = 16 FR + 16 AR translations"
    },
    {
      "url": "https://timacagro.dz/wp-json/wc/store/v1/products?per_page=100",
      "status": 200,
      "note": "32 items, same 16 products; no attributes/composition"
    },
    {
      "url": "https://timacagro.dz/wp-json/wp/v2/technology",
      "status": 200,
      "note": "empty"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/timasprint/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-sulfacid/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-mix/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-iii/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-ii/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/ksc-i/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/fosfactyl/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/d-coder-superbe-6-8-18/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/fertilisant/bioactyl-npk-8-10-22/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-469/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/maxifruit/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-magical/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertileader-954/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-gzb/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/fertiactyl-green-extreme/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/produits/nutrition-vegetale/biostimulant/eurofit-max/",
      "status": 200,
      "note": "product page"
    },
    {
      "url": "https://timacagro.dz/blog/proximite/lancement-de-la-campagne-de-ble-2026-2027/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/proximite/journee-technique-a-el-oued-a-la-rencontre-de-nos-agriculteurs-de-la-region/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/nos-equipes/derriere-chaque-parcelle-une-passion/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/nos-equipes/former-les-ingenieurs-de-demain-un-engagement-au-coeur-du-sud/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/au-coeur-de-lagronomie/decouvrez-notre-film-institutionnel/",
      "status": 200,
      "note": "blog: not text-scanned (video page)"
    },
    {
      "url": "https://timacagro.dz/blog/au-coeur-de-lagronomie/programme-mourafaka-le-film/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/au-coeur-de-lagronomie/de-lagronomie-a-limpact/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/tout-savoir-sur-la-nutrition-vegetale/difference-entre-biostimulants-et-engrais/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/tout-savoir-sur-la-nutrition-vegetale/quest-ce-que-lazote/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    },
    {
      "url": "https://timacagro.dz/blog/tout-savoir-sur-la-nutrition-vegetale/quest-ce-que-le-potassium/",
      "status": 200,
      "note": "blog: scanned for product names/doses, none found"
    }
  ],
  "documents": [
    {
      "url": "https://roullier.sharepoint.com/:b:/r/sites/Website-Media/1X/Catalogue%20produit%20Timac%20Agro%20Algerie.pdf",
      "status": "failed: redirects to Microsoft sign-in (Roullier tenant); robots-disallowed for fetchers",
      "linked_from": "14 products"
    },
    {
      "url": "https://api.roullier.com/web-product/file/1X/engrais%20solides%20ALG.pdf",
      "status": "failed: HTTP 404 {\"detail\":\"Not Found\"}",
      "linked_from": "timasprint"
    },
    {
      "url": "https://api.roullier.com/web-product/file/1X/leaflet%20Maxifruit.pdf",
      "status": "failed: HTTP 404 {\"detail\":\"Not Found\"}",
      "linked_from": "maxifruit"
    }
  ]
}
```

---

## 5. Image download scripts

`download_images.ps1` (Windows PowerShell):

```powershell
# Downloads the original Timac Agro Algérie product images into .\images\ (run from the timac folder)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path images | Out-Null
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/atb-plus-timasprint-mppa-duo-50kg-min.png' -OutFile 'images\timasprint_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/01/sulfacid-lcn_20l_30kg-624x798-1.png' -OutFile 'images\ksc-sulfacid_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc-mix.png' -OutFile 'images\ksc-mix_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc3_new.png' -OutFile 'images\ksc-iii_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc2_new.png' -OutFile 'images\ksc-ii_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc1_new.png' -OutFile 'images\ksc-i_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/fosfactyl-3-22-mppa-duo-50kg.png' -OutFile 'images\fosfactyl_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/d-coder-superbe-50kg-min.png' -OutFile 'images\d-coder-superbe-6-8-18_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/10/bioactyl-superbe-mppa-duo-50kg-min.png' -OutFile 'images\bioactyl-npk-8-10-22_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader_kaleo_10l.png' -OutFile 'images\fertileader-469_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/09/maxifruit-10l.png' -OutFile 'images\maxifruit_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader-magical.png' -OutFile 'images\fertileader-magical_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader-vital.png' -OutFile 'images\fertileader-954_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/07/fertiactyl_gz.png' -OutFile 'images\fertiactyl-gzb_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertiactyl20green20extreme_box.png' -OutFile 'images\fertiactyl-green-extreme_1.png'
Invoke-WebRequest -Uri 'https://timacagro.dz/app/uploads/sites/30/2025/08/eurofit-max.png' -OutFile 'images\eurofit-max_1.png'

```

`download_images.sh` (bash):

```bash
#!/usr/bin/env bash
# Downloads the original Timac Agro Algérie product images into ./images/
cd "$(dirname "$0")" && mkdir -p images
curl -fL --retry 3 -o 'images/timasprint_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/atb-plus-timasprint-mppa-duo-50kg-min.png'
curl -fL --retry 3 -o 'images/ksc-sulfacid_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/01/sulfacid-lcn_20l_30kg-624x798-1.png'
curl -fL --retry 3 -o 'images/ksc-mix_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc-mix.png'
curl -fL --retry 3 -o 'images/ksc-iii_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc3_new.png'
curl -fL --retry 3 -o 'images/ksc-ii_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc2_new.png'
curl -fL --retry 3 -o 'images/ksc-i_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/ksc1_new.png'
curl -fL --retry 3 -o 'images/fosfactyl_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/fosfactyl-3-22-mppa-duo-50kg.png'
curl -fL --retry 3 -o 'images/d-coder-superbe-6-8-18_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/d-coder-superbe-50kg-min.png'
curl -fL --retry 3 -o 'images/bioactyl-npk-8-10-22_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/10/bioactyl-superbe-mppa-duo-50kg-min.png'
curl -fL --retry 3 -o 'images/fertileader-469_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader_kaleo_10l.png'
curl -fL --retry 3 -o 'images/maxifruit_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/09/maxifruit-10l.png'
curl -fL --retry 3 -o 'images/fertileader-magical_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader-magical.png'
curl -fL --retry 3 -o 'images/fertileader-954_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertileader-vital.png'
curl -fL --retry 3 -o 'images/fertiactyl-gzb_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/07/fertiactyl_gz.png'
curl -fL --retry 3 -o 'images/fertiactyl-green-extreme_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/08/fertiactyl20green20extreme_box.png'
curl -fL --retry 3 -o 'images/eurofit-max_1.png' 'https://timacagro.dz/app/uploads/sites/30/2025/08/eurofit-max.png'

```

---

## 6. Regenerate products.csv (optional)

```python
import json, csv
p = json.load(open("products.json", encoding="utf-8"))
cols = ["id","name","category","subcategory","formulation","physical_form","use_type","range_name","found_in","source_url","scraped_at"]
with open("products.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(cols + ["target_crops","packaging","composition"])
    for r in p:
        w.writerow([r.get(c) for c in cols] + [" | ".join(r["target_crops"]), " | ".join(x["size_raw"] for x in r["packaging"]),
                   " | ".join(f"{c['element']}={c['value']}" for c in r["composition"])])
```
