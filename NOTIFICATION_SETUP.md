# Digital Seva Kendra notification setup (no Twilio)

Digital Seva Kendra sends automated customer status updates and reminders through **Fast2SMS SMS only**.

## Render environment

Keep this variable on both the web service and the scheduled-task service:

```env
FAST2SMS_API_KEY=your_fast2sms_key
```

No third-party messaging account, sender number, WhatsApp sender, or notification-channel selector is needed. The application ignores any legacy provider variables left in a Render environment, but you can remove unused messaging variables for a clean configuration.

## Consent

Customers must explicitly opt in to SMS updates on the appointment or application form. If they do not consent, no message is sent. If `FAST2SMS_API_KEY` is empty, dispatch logs are marked `not_configured`; the website does not claim that an SMS was delivered.

## WhatsApp

Public-site WhatsApp buttons remain click-to-chat links. They open the customer's WhatsApp app so the customer can start a conversation manually. The project does not send automated WhatsApp notifications.

## Cost and free testing

Fast2SMS does not charge for the API key itself, but outbound SMS is charged per message. New accounts may receive test credit; after that a wallet recharge is required. The current integration uses Fast2SMS Quick SMS (`route=q`), so Quick API Access must be enabled and the account must meet Fast2SMS's current Quick SMS recharge conditions. Verify current requirements and rates in the Fast2SMS dashboard before using customer messaging.

If you do not want to spend money, remove/leave empty `FAST2SMS_API_KEY`. Automated SMS will remain disabled, while customers can still view their application status in the portal and use the public click-to-chat contact links.

## Deploy

1. Deploy this updated source archive.
2. In Render, keep `FAST2SMS_API_KEY` set on the web service and scheduled-task service if you want SMS reminders.
3. Remove any old, unused paid-provider variables from Render if you had added them earlier. They are not used by this version.
4. The Docker startup applies the new `0035_sms_only_notification_consent_labels` migration automatically.
