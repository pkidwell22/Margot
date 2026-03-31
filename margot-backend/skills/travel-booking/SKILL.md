---
name: travel-booking
description: Travel booking automation for flights, hotels, and car rentals across major travel sites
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
  - book flight
  - find hotel
  - book hotel
  - rent car
  - travel booking
  - search flights
  - find flights
  - vacation
domains:
  - google.com/travel
  - expedia.com
  - booking.com
  - kayak.com
  - airbnb.com
  - hotels.com
  - priceline.com
url_patterns:
  - /flights/**
  - /hotels/**
  - /travel/**
  - /cars/**
tags:
  - travel
  - flights
  - hotels
  - booking
  - rental
max_context_tokens: 1500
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
  - travel-booking

---

# Travel Booking Automation

## Flight Search

### Google Flights (`google.com/travel/flights`)
- Best starting point for flight comparison
- From/To fields: click and type city name or airport code, select from autocomplete
- Date picker: click the date field, a calendar appears. Click departure date, then return date
- One-way vs. Round trip: toggle at the top of the search form
- Passengers: click the passenger dropdown to add adults/children
- Class: Economy, Premium Economy, Business, First — dropdown selector
- Click "Search" or "Explore" to see results
- Results sort by "Best" (price + duration balance) by default

### General Flight Search Pattern
1. Enter origin city/airport
2. Enter destination city/airport
3. Select dates (departure and return for round trip)
4. Set passenger count and cabin class
5. Click search
6. Review results — sort by price, duration, or number of stops
7. Click "Select" on preferred flight to see booking options

### Gotchas
- **Date picker navigation**: Calendar widgets vary — some use month arrows, others scroll. Look for < > or arrow buttons to change months
- **Airport disambiguation**: Cities with multiple airports (NYC: JFK, LGA, EWR) — select the correct one from autocomplete
- **Flexible dates**: Some search forms allow ±3 days flexibility — check/uncheck as needed
- **Price changes**: Flight prices change rapidly — prices shown in search results may differ on the booking page
- **Multi-step booking**: After selecting a flight, you may be redirected to the airline's website to complete booking
- **Popup interstitials**: "Sign up for price alerts" popups are common — dismiss before proceeding

## Hotel Search

### Booking.com
- Search bar: enter city/region name
- Dates: check-in and check-out date pickers
- Guests: rooms, adults, children dropdowns
- Results page: list/grid of properties with price, rating, location
- Filters: star rating, price range, property type, amenities, guest rating
- Map view available for location-based browsing

### Airbnb
- Search bar: "Where", "Check in", "Check out", "Who" sections
- Search results show listing cards with price per night, ratings
- Filters: price range, rooms/beds, property type, amenities, instant book
- Map on the right side shows locations — hovering highlights the listing

### General Hotel Pattern
1. Enter destination city or area
2. Set check-in and check-out dates
3. Set guest count
4. Search
5. Apply filters (price, star rating, amenities)
6. Sort results (price, rating, distance)
7. Click a property to view details
8. Review room options, cancellation policy, total price
9. Click "Reserve" or "Book now" to proceed to checkout

### Gotchas
- **"Including taxes" vs "Excluding taxes"**: Total prices may differ from the per-night rate shown
- **Non-refundable rates**: Some cheap rates are non-refundable — check the cancellation policy
- **Member pricing**: Some sites show lower prices only for logged-in users
- **Map overlays**: Map view can block result interaction — close or minimize if needed
- **Currency conversion**: Prices may be in local currency — check the currency selector

## Car Rental

### General Pattern
1. Enter pickup location (city, airport, or address)
2. Enter return location (same or different)
3. Set pickup and return dates and times
4. Search
5. Filter by car type (economy, compact, SUV, etc.), transmission, fuel type
6. Sort by price or rating
7. Select a vehicle and proceed to booking

### Gotchas
- **Insurance upsells**: Multiple optional insurance/coverage add-ons during checkout
- **Driver age**: Some rentals charge extra for drivers under 25
- **Fuel policy**: Full-to-full vs. prepaid — check before booking

## General Tips

- Use Google Flights/Hotels for initial comparison, then book directly on the provider's site for best prices
- Always verify the total price (including taxes and fees) before completing a booking
- Check cancellation policies before confirming — free cancellation is preferred
- Screenshot or note confirmation numbers after booking
- Be cautious with "last room available" or "price will go up" urgency messaging — these are sales tactics
