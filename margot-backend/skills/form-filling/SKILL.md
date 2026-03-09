---
name: form-filling
description: General web form filling patterns including text inputs, dropdowns, checkboxes, radio buttons, date pickers, and file uploads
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
  - fill out form
  - fill in form
  - complete form
  - submit form
  - enter information
  - fill application
domains: []
url_patterns: []
tags:
  - form
  - input
  - filling
  - submission
  - registration
max_context_tokens: 1500
allowed_tools:
  - browser_click
  - browser_type
  - browser_press_key
  - browser_select_option
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - form-filling

---

# General Form Filling

## Input Types & How to Handle Them

### Text Inputs (`<input type="text">`, `<input type="email">`, `<textarea>`)
- Use `browser_click` on the field to focus it, then `browser_type` to enter text
- If the field has pre-existing text, click the field first and use Ctrl+A to select all, then type the new value (this replaces the old text)
- For email fields, ensure the value includes `@` and a domain

### Password Fields (`<input type="password">`)
- Same as text inputs — click to focus, then type
- The text will be masked but enters normally

### Dropdowns (`<select>`)
- Use `browser_select_option` with the `ref` of the select element and the desired value
- Alternatively, click the dropdown to open it, then click the desired option
- For custom (non-native) dropdowns built with divs/spans: click the trigger element, wait for options to appear, then click the desired option

### Checkboxes (`<input type="checkbox">`)
- Click the checkbox element or its associated label to toggle
- Check the current state (checked/unchecked) in the snapshot before clicking — only click if the state needs to change

### Radio Buttons (`<input type="radio">`)
- Click the radio button or its label to select it
- Only one in a group can be selected — clicking a new one deselects the previous

### Date Pickers
- **Native date inputs** (`<input type="date">`): Use `browser_type` with format `YYYY-MM-DD`
- **Custom date pickers** (calendar widgets): Click the date input to open the calendar, navigate months with arrows, then click the target date
- **Split date fields** (separate month/day/year dropdowns): Handle each dropdown individually

### File Uploads (`<input type="file">`)
- Use `browser_click` on the file input or its label/button
- The native file dialog will open — this may require user intervention as automated file selection is limited in the browser context

### Phone Number Fields
- Some use input masks or auto-formatting — type digits and let the mask handle formatting
- International number fields may have a country code dropdown before the number input

### Autocomplete / Typeahead Fields
- Type a few characters and wait for suggestions to appear
- Click the desired suggestion from the dropdown
- If no suggestions appear, type the full value and press Tab or Enter to confirm

## Multi-Step Forms (Wizards)

1. Fill all visible fields on the current step
2. Click "Next" / "Continue" / forward arrow
3. Wait for the next step to load (watch for new form fields in snapshot)
4. Repeat until the final step
5. Review the summary page if one exists
6. Click "Submit" / "Finish" / "Complete"

## Form Validation

- Look for error messages after submission attempts — they appear near invalid fields or at the top of the form
- Red borders or error icons indicate fields that need correction
- Required fields are often marked with `*` or have `required` attribute
- Fix validation errors by clicking the indicated field and correcting the value

## Gotchas

- **Auto-focus**: Some forms auto-focus a field on load — check which field has focus before typing
- **Hidden required fields**: Some fields only become required based on other selections (conditional logic)
- **Tab order**: Pressing Tab moves between fields in a logical order — useful for sequential filling
- **CAPTCHA before submission**: Some forms show CAPTCHA only when the submit button is clicked
- **Two-column layouts**: Fields may appear side by side — follow the visual left-to-right, top-to-bottom order
- **Form resets**: Navigating away and back may clear entered data — fill all fields before submitting
- **Confirmation dialogs**: After submission, a "Are you sure?" dialog may appear — confirm to proceed
