---
name: applescript-contacts-read
description: Search and read contact information from the Contacts app
requires:
  os:
    - darwin
agent_types:
  - coordinator
triggers:
  - find contact
  - search contact
  - get phone number
  - get email address
  - look up contact
  - contact info
  - what is phone number
  - what is email
allowed_tools:
  - run_applescript
tags:
  - applescript
  - contacts
  - address book
  - search
max_context_tokens: 1200
slash_commands:
  - applescript-contacts-read

---

# Read Contacts with AppleScript

## Overview

Use AppleScript to search and retrieve contact information from the macOS Contacts app. Find contacts by name and get their phone numbers, emails, and other details.

## Instructions

Search contacts by first name, last name, or full name. Return the specific information the user is asking for (phone, email, address, etc.).

## Example Scripts

### Find Contact by Name

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "John"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        return name of p
    else
        return "No contact found"
    end if
end tell
```

### Get Phone Number

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "John Doe"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        set phoneList to value of phones of p
        if (count of phoneList) > 0 then
            return item 1 of phoneList
        else
            return "No phone number found"
        end if
    else
        return "Contact not found"
    end if
end tell
```

### Get All Phone Numbers

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "Jane"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        set phoneInfo to ""
        repeat with ph in phones of p
            set phoneInfo to phoneInfo & label of ph & ": " & value of ph & linefeed
        end repeat
        if phoneInfo is "" then
            return "No phone numbers"
        else
            return phoneInfo
        end if
    else
        return "Contact not found"
    end if
end tell
```

### Get Email Address

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "Bob"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        set emailList to value of emails of p
        if (count of emailList) > 0 then
            return item 1 of emailList
        else
            return "No email found"
        end if
    else
        return "Contact not found"
    end if
end tell
```

### Get Full Contact Details

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "Alice"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        set info to "Name: " & name of p & linefeed

        if organization of p is not missing value then
            set info to info & "Company: " & organization of p & linefeed
        end if

        if job title of p is not missing value then
            set info to info & "Title: " & job title of p & linefeed
        end if

        -- Phones
        repeat with ph in phones of p
            set info to info & "Phone (" & label of ph & "): " & value of ph & linefeed
        end repeat

        -- Emails
        repeat with em in emails of p
            set info to info & "Email (" & label of em & "): " & value of em & linefeed
        end repeat

        return info
    else
        return "Contact not found"
    end if
end tell
```

### Search by Organization

```applescript
tell application "Contacts"
    set foundPeople to people whose organization contains "Acme"
    set results to ""
    repeat with p in foundPeople
        set results to results & name of p & linefeed
    end repeat
    if results is "" then
        return "No contacts found at that company"
    else
        return results
    end if
end tell
```

### Get Address

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "Charlie"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        set addrList to addresses of p
        if (count of addrList) > 0 then
            set addr to item 1 of addrList
            set addrText to street of addr & linefeed & city of addr & ", " & state of addr & " " & zip of addr
            return addrText
        else
            return "No address found"
        end if
    else
        return "Contact not found"
    end if
end tell
```

### Count Contacts

```applescript
tell application "Contacts"
    set totalContacts to count of people
    return "You have " & totalContacts & " contacts"
end tell
```

### List All Contacts

```applescript
tell application "Contacts"
    set allNames to name of every person
    set output to ""
    repeat with n in allNames
        set output to output & n & linefeed
    end repeat
    return output
end tell
```

### Search Multiple Matches

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "Smith"
    set results to ""
    repeat with p in foundPeople
        set results to results & name of p
        set phoneList to value of phones of p
        if (count of phoneList) > 0 then
            set results to results & " - " & item 1 of phoneList
        end if
        set results to results & linefeed
    end repeat
    if results is "" then
        return "No contacts found"
    else
        return results
    end if
end tell
```

### Get Notes for Contact

```applescript
tell application "Contacts"
    set foundPeople to people whose name contains "David"
    if (count of foundPeople) > 0 then
        set p to item 1 of foundPeople
        if note of p is not missing value then
            return note of p
        else
            return "No notes for this contact"
        end if
    else
        return "Contact not found"
    end if
end tell
```

## Required Parameters

- **Name or search term**: The name (partial or full) to search for

## Notes

- Search is case-insensitive for "contains" matching
- Use "whose name is" for exact matching, "whose name contains" for partial
- A person may have multiple phones/emails; iterate to get all
- Properties that may be missing should be checked with "is not missing value"
- Contact groups can also be queried: `name of every group`
