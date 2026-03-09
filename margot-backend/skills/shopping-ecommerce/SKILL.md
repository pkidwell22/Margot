---
name: shopping-ecommerce
description: E-commerce browsing, product search, cart management, and checkout flow automation
homepage:
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - buy product
  - add to cart
  - shopping
  - find product
  - compare prices
  - checkout
  - order online
  - shop for
domains:
  - amazon.com
  - walmart.com
  - target.com
  - ebay.com
  - bestbuy.com
url_patterns:
  - /cart**
  - /checkout**
  - /product/**
  - /dp/**
tags:
  - shopping
  - ecommerce
  - cart
  - checkout
  - products
max_context_tokens: 1400
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_select_option
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - shopping-ecommerce

---

# E-Commerce & Shopping Automation

## Product Search

1. Navigate to the retailer's website
2. Find the search bar (usually top-center or top-right, with placeholder text like "Search")
3. Type the product query
4. Press Enter or click the search icon
5. Wait for search results to load

**Search refinement**:
- Filter sidebar (left side usually): price range, brand, ratings, category, availability
- Sort dropdown (top of results): relevance, price low-to-high, price high-to-low, rating, newest
- Click filter options to narrow results — page may reload or update dynamically

## Product Details

On a product page, key information to extract:
- **Title/Name**: Main heading
- **Price**: Look for current price (may have strikethrough for original price and a sale price)
- **Availability**: "In Stock", "Out of Stock", "Ships in X days", "Only X left"
- **Rating**: Star rating and number of reviews
- **Variants**: Size, color, quantity selectors (usually dropdowns or clickable swatches)
- **Description**: Below the fold or in expandable sections

## Cart Operations

**Adding to cart**:
1. Select any required variants (size, color, quantity)
2. Click "Add to Cart" / "Add to Bag" button
3. Look for confirmation: cart icon counter updates, or a success toast/modal appears
4. Some sites redirect to the cart page; others show a flyout/mini-cart

**Viewing cart**:
- Click the cart icon (usually top-right corner, shows item count)
- Cart page lists items with: product name, quantity, price, remove button
- Update quantity with +/- buttons or quantity input field
- Remove items with "Remove" or trash icon

## Checkout Flow

Typical checkout steps:
1. **Cart review**: Verify items, quantities, prices. Click "Proceed to Checkout" or "Checkout"
2. **Shipping address**: Fill in or select saved address
3. **Shipping method**: Choose delivery speed (standard, express, etc.)
4. **Payment method**: Select or enter payment info — **STOP: never enter payment details automatically. Report to user.**
5. **Order review**: Final summary with total. Click "Place Order" / "Submit Order"
6. **Confirmation**: Order number and estimated delivery displayed

## Common Gotchas

- **"Add to Cart" vs "Buy Now"**: "Buy Now" often skips the cart and goes directly to checkout
- **Login required**: Many sites require login before checkout — handle authentication first
- **Price changes**: Prices may change between search results and product page, or between product page and cart
- **Out of stock after adding**: Items can sell out between adding to cart and checkout
- **Promotional popups**: Newsletter signups, "get 10% off" overlays — dismiss before interacting with the product page
- **Size/color must be selected**: "Add to Cart" may be disabled until all required variants are selected
- **Promo code field**: Usually on the cart or checkout page — look for "Coupon", "Promo code", or "Discount code" input
- **Guest checkout vs. account checkout**: Some sites allow checkout without an account

## Site-Specific Notes

**Amazon**: Uses `#add-to-cart-button` for the main add button. "Buy Now" bypasses cart. Product pages have extensive below-fold content. Search uses `#twotabsearchtextbox` for the search field.

**Walmart**: Product availability varies by store location. "Add to Cart" may show store pickup vs. shipping options.

**eBay**: Auction vs. Buy It Now items. Auction items have bid functionality. "Add to cart" only works on Buy It Now listings.

## Tips

- Always verify the correct product is selected before adding to cart (check title, variant, seller)
- For price comparison, open products in new tabs or extract prices from search results
- Look for "Subscribe & Save" or recurring delivery options that may be pre-selected — uncheck if not desired
- Check the shipping address and delivery date before confirming orders
