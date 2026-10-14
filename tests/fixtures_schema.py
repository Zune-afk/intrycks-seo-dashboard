"""A sample page for the Schema checker: structured data in all three formats, with known mistakes.

The expected findings, worked out by hand from schema.org 30.1's definitions:
Errors (7)
  1. Dentist: phone isn't a schema.org property (telephone is the property)
  2. Dentist: address > postalcode isn't a schema.org property; schema.org has postalCode
  3. Dentist: author isn't a property of Dentist (schema.org has it on CreativeWork and Rating)
  4. LocalBuisness isn't a schema.org type; schema.org has LocalBusiness
  5. The fourth JSON-LD block isn't valid JSON (a comma is missing)
  6. Product: reviewCount isn't a property of Product (it belongs to AggregateRating)
  7. The itemprop "description" outside any itemscope
Warnings (6)
  1. Dentist: foundingDate "March 2010" isn't a date
  2. Dentist: the second opening hours' dayOfWeek "Mondays" isn't a DayOfWeek value
  3. Dentist: serviceArea has been replaced by areaServed
  4. Product: offers > priceValidUntil "2026-13-01" isn't a date (there's no 13th month)
  5. Product: brand holds a Person, but schema.org expects Brand or Organization
  6. Person: birthDate "1980-02-30" isn't a date (there's no 30 February)
Not checked: the block whose @context is another vocabulary.
"""

HTTPS = "https:" + "/" * 2
SITE = HTTPS + "clientdental.com/"
SCHEMA = HTTPS + "schema.org"

PAGE = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Client Dental</title>
<script type="application/ld+json">
{{
  "@context": "{SCHEMA}",
  "@type": "Dentist",
  "name": "Client Dental",
  "telephone": "+1 952-555-0100",
  "phone": "+1 952-555-0100",
  "address": {{
    "@type": "PostalAddress",
    "streetAddress": "4930 Excelsior Blvd",
    "addressLocality": "St Louis Park",
    "postalcode": "55416"
  }},
  "foundingDate": "March 2010",
  "openingHoursSpecification": [
    {{"@type": "OpeningHoursSpecification", "dayOfWeek": "{SCHEMA}/Monday", "opens": "08:00", "closes": "17:00"}},
    {{"@type": "OpeningHoursSpecification", "dayOfWeek": "Mondays", "opens": "08:00", "closes": "17:00"}}
  ],
  "aggregateRating": {{"@type": "AggregateRating", "ratingValue": "4.8", "reviewCount": "512"}},
  "author": "Dr. Lee",
  "image": "{SITE}logo.png",
  "serviceArea": {{"@type": "City", "name": "St Louis Park"}}
}}
</script>
<script type="application/ld+json">
{{"@context": "{SCHEMA}/", "@graph": [
  {{"@type": "WebSite", "name": "Client Dental", "url": "{SITE}"}},
  {{"@type": "BreadcrumbList", "itemListElement": [
    {{"@type": "ListItem", "position": 1, "name": "Home", "item": "{SITE}"}}]}},
  {{"@type": "LocalBuisness", "name": "Typo"}}
]}}
</script>
<script type="application/ld+json">

{{"@context": "{SCHEMA}", "@type": "Organization",
  "name": "Broken" "url": "{SITE}"}}
</script>
<script type="application/ld+json">
{{"@context": {{"@vocab": "{HTTPS}example.org/terms/"}}, "@type": "Thing", "label": "Another vocabulary"}}
</script>
</head>
<body>
<div itemscope itemtype="{SCHEMA}/Product">
  <h1 itemprop="name">Teeth whitening kit</h1>
  <span itemprop="reviewCount">12</span>
  <div itemprop="offers" itemscope itemtype="{SCHEMA}/Offer">
    <meta itemprop="price" content="49.00">
    <meta itemprop="priceCurrency" content="USD">
    <link itemprop="availability" href="{SCHEMA}/InStock">
    <meta itemprop="priceValidUntil" content="2026-13-01">
  </div>
  <div itemprop="brand" itemscope itemtype="{SCHEMA}/Person"><span itemprop="name">Dr. Lee</span></div>
</div>
<p itemprop="description">An itemprop outside any item.</p>
<div vocab="{SCHEMA}/" typeof="Person">
  <span property="name">Dr. Ann Lee</span>
  <span property="jobTitle">Dentist</span>
  <a property="url" href="{SITE}team/ann-lee">Profile</a>
  <span property="birthDate">1980-02-30</span>
</div>
</body>
</html>
"""

CLEAN = f"""<html><head><script type="application/ld+json">
{{"@context": "{SCHEMA}", "@type": "LocalBusiness", "name": "Clean Co", "telephone": "+1 952-555-0100",
 "address": {{"@type": "PostalAddress", "postalCode": "55416"}}, "openingHours": "Mo-Fr 08:00-17:00"}}
</script></head><body><p>No problems here.</p></body></html>"""

NONE = "<html><head><title>Plain page</title></head><body><p>No structured data.</p></body></html>"

# A product page as WordPress plugins write it: one plugin's Product on its own (line 3), then a Rank Math style
# @graph whose nodes link to each other by @id (line 7), then a block with no @type that adds to the graph's
# Product by its @id, as BBC pages do (line 22).
# Expected, worked out by hand, as validator.schema.org lists it:
#   3 items: Product #schema-1 (line 3), Product #product (line 7), BreadcrumbList (line 7). The Organization, logo,
#     WebSite and ItemPage are linked from the Product, directly or through each other, so they show inside it.
#   The last block is the same node as the Product (same @id): its sku joins the Product, no item of its own.
#   1 error: the Organization's telphone (schema.org has telephone), at
#     mainEntityOfPage > isPartOf > publisher > telphone. The Organization is also the offer's seller, but its
#     mistake is counted once.
#   primaryImageOfPage links to #image, which the page doesn't describe: shown as a link, not an error.
GRAPH = f"""<!doctype html>
<html><head>
<script type="application/ld+json">
{{"@context": "{SCHEMA}", "@type": "Product", "@id": "{SITE}whitening/#schema-1", "name": "Whitening kit",
 "offers": {{"@type": "Offer", "price": "49.00", "priceCurrency": "USD", "availability": "InStock"}}}}
</script>
<script type="application/ld+json">
{{"@context": "{SCHEMA}", "@graph": [
  {{"@type": "Organization", "@id": "{SITE}#organization", "name": "Client Dental", "telphone": "+1 952-555-0100",
   "logo": {{"@id": "{SITE}#logo"}}}},
  {{"@type": "ImageObject", "@id": "{SITE}#logo", "url": "{SITE}logo.png"}},
  {{"@type": "WebSite", "@id": "{SITE}#website", "url": "{SITE}", "publisher": {{"@id": "{SITE}#organization"}}}},
  {{"@type": "ItemPage", "@id": "{SITE}whitening/#webpage", "name": "Whitening kit", "isPartOf": {{"@id": "{SITE}#website"}},
   "primaryImageOfPage": {{"@id": "{SITE}whitening/#image"}}}},
  {{"@type": "Product", "@id": "{SITE}whitening/#product", "name": "Whitening kit",
   "mainEntityOfPage": {{"@id": "{SITE}whitening/#webpage"}},
   "offers": {{"@type": "Offer", "price": "49.00", "priceCurrency": "USD", "seller": {{"@id": "{SITE}#organization"}}}}}},
  {{"@type": "BreadcrumbList", "@id": "{SITE}whitening/#breadcrumb", "itemListElement": [
    {{"@type": "ListItem", "position": 1, "name": "Home", "item": "{SITE}"}}]}}
]}}
</script>
<script type="application/ld+json">
{{"@context": "{SCHEMA}", "@id": "{SITE}whitening/#product", "sku": "WK-1"}}
</script>
</head><body><p>Whitening kit</p></body></html>
"""

# Pages the simulated web serves: address -> (HTTP status, content type, body)
PAGES = {
    SITE + "schema-sample": (200, "text/html; charset=utf-8", PAGE),
    SITE + "clean": (200, "text/html", CLEAN),
    SITE + "plain": (200, "text/html; charset=utf-8", NONE),
    SITE + "whitening/": (200, "text/html; charset=utf-8", GRAPH),
    SITE + "blocked": (403, "text/html", "<html><body>Access denied</body></html>"),
    SITE + "file.pdf": (200, "application/pdf", "%PDF-1.7"),
}

# Addresses that redirect: requested -> where the site sends the browser
REDIRECTS = {SITE + "old-schema-page": SITE + "schema-sample"}
