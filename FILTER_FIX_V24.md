# EasyWallet V24 - Filter duplication fix

- Desktop (>= 992px): the original inline filter form is the only filter UI shown.
- Tablet/mobile (< 992px): the inline form is hidden and exactly one "Filtrer ..." button opens the modal filter.
- Added defensive cleanup so the responsive script cannot inject duplicate filter triggers.
- Resizing from mobile to desktop closes any leftover filter modal/backdrop and restores the inline form.
- Client action toolbar now switches to compact/modal filter behavior only below 992px.
