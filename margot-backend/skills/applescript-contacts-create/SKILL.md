---
name: applescript-contacts-create
description: Create and add new contacts to the Contacts app
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - add contact
  - new contact
  - create contact
  - save contact
  - add to contacts
  - add phone number
  - add email address
allowed_tools:
  - run_applescript
tags:
  - applescript
  - contacts
  - address book
max_context_tokens: 1200
slash_commands:
  - applescript-contacts-create

---

# Create Contacts with AppleScript

## Overview

Use AppleScript to create new contacts in the macOS Contacts app. Add names, phone numbers, emails, addresses, and other contact information.

## Instructions

Contacts are created as "person" objects. Gather the necessary information from the user before creating the contact. Multiple emails, phones, and addresses can be added.

## Example Scripts

### Create Simple Contact

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"John", last name:"Doe"}
    save
end tell
return "Contact created: John Doe"
```

### Create Contact with Phone

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Jane", last name:"Smith"}
    make new phone at end of phones of newPerson with properties {label:"mobile", value:"555-123-4567"}
    save
end tell
return "Contact created with phone number"
```

### Create Contact with Email

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Bob", last name:"Johnson"}
    make new email at end of emails of newPerson with properties {label:"work", value:"bob.johnson@company.com"}
    save
end tell
return "Contact created with email"
```

### Create Full Contact

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Alice", last name:"Williams", organization:"Acme Corp", job title:"Engineer"}

    -- Add phone numbers
    make new phone at end of phones of newPerson with properties {label:"mobile", value:"555-111-2222"}
    make new phone at end of phones of newPerson with properties {label:"work", value:"555-333-4444"}

    -- Add emails
    make new email at end of emails of newPerson with properties {label:"home", value:"alice@personal.com"}
    make new email at end of emails of newPerson with properties {label:"work", value:"alice@acme.com"}

    save
end tell
return "Full contact created for Alice Williams"
```

### Create Contact with Address

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Charlie", last name:"Brown"}

    make new address at end of addresses of newPerson with properties {label:"home", street:"123 Main St", city:"San Francisco", state:"CA", zip:"94102", country:"USA"}

    save
end tell
return "Contact created with address"
```

### Create Contact with Notes

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"David", last name:"Lee", note:"Met at conference 2024. Interested in collaboration."}
    save
end tell
return "Contact created with notes"
```

### Create Contact with Birthday

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Emma", last name:"Davis", birth date:date "March 15, 1990"}
    save
end tell
return "Contact created with birthday"
```

### Create Company Contact

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {organization:"Tech Startup Inc", first name:"", last name:""}
    make new phone at end of phones of newPerson with properties {label:"main", value:"555-000-1111"}
    make new email at end of emails of newPerson with properties {label:"work", value:"info@techstartup.com"}
    save
end tell
return "Company contact created"
```

### Add to Existing Contact Group

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Frank", last name:"Garcia"}
    make new phone at end of phones of newPerson with properties {label:"mobile", value:"555-999-8888"}

    -- Add to group (group must exist)
    set targetGroup to group "Work"
    add newPerson to targetGroup

    save
end tell
return "Contact created and added to Work group"
```

### Create Contact with Multiple Details

```applescript
tell application "Contacts"
    set newPerson to make new person with properties {first name:"Grace", last name:"Kim", organization:"Design Co", job title:"Creative Director", note:"Freelance designer"}

    -- Multiple phones
    make new phone at end of phones of newPerson with properties {label:"mobile", value:"555-123-0001"}
    make new phone at end of phones of newPerson with properties {label:"work", value:"555-123-0002"}

    -- Multiple emails
    make new email at end of emails of newPerson with properties {label:"home", value:"grace@email.com"}
    make new email at end of emails of newPerson with properties {label:"work", value:"grace@designco.com"}

    -- Social profiles (URL-based)
    make new url at end of urls of newPerson with properties {label:"homepage", value:"https://gracekim.design"}

    save
end tell
return "Contact created: Grace Kim"
```

## Required Parameters

- **First name** and/or **Last name**: At minimum, a name is required
- Additional fields as needed: phone, email, organization, address, notes

## Notes

- Always call `save` after making changes
- Labels for phones: "mobile", "home", "work", "main", "iPhone", etc.
- Labels for emails: "home", "work", etc.
- Contacts sync via iCloud if configured
- Use proper date format for birthdays: "Month Day, Year"
- Groups must exist before adding contacts to them
