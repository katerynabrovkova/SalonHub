/**
 * The exception list of the "no hardcoded colours or arbitrary sizes in the
 * frontend source" test (docs/DECISIONS.md § Frontend › "Design system",
 * Verification): today's findings per file (relative to `frontend/src`) and
 * per category. The tree must match it exactly.
 *
 * Its numbers may only go down: lower a count when a value is replaced by a
 * token, remove an entry when a file has none left, and never add a file or
 * raise a number. It must be empty at the end of Stage 20. The generated
 * palette CSS and its generator never go into it.
 */
import type { ExceptionList } from "./scanHardcodedValues";

export const HARDCODED_VALUE_EXCEPTIONS = {
  "app/AssistantChat.tsx": {
    "palette-colour": 58,
    "text-size": 10,
    radius: 11,
    "shadow-blur": 1,
    arbitrary: 4,
    spacing: 1,
  },
  "app/AssistantProposalCard.tsx": { "palette-colour": 15, "text-size": 6, radius: 1 },
  "app/AssistantWidget.tsx": {
    "palette-colour": 17,
    "text-size": 1,
    radius: 3,
    "shadow-blur": 2,
    arbitrary: 6,
  },
  "app/NavigationProgress.tsx": { "palette-colour": 1, arbitrary: 1 },
  "app/PasswordField.tsx": { "palette-colour": 2, "text-size": 2, spacing: 1 },
  "app/[locale]/appointments/[id]/manage/ManageAppointment.tsx": {
    "palette-colour": 3,
    "text-size": 1,
  },
  "app/[locale]/appointments/[id]/manage/page.tsx": { "palette-colour": 2 },
  "app/[locale]/booking/AccountBookingForm.tsx": { "palette-colour": 4, "text-size": 2 },
  "app/[locale]/booking/BookingStep4.tsx": { "palette-colour": 6, radius: 3 },
  "app/[locale]/booking/BookingSummary.tsx": {
    "palette-colour": 4,
    "text-size": 1,
    radius: 1,
    spacing: 1,
  },
  "app/[locale]/booking/DateTimeSelectionGrid.tsx": { "palette-colour": 4, radius: 2 },
  "app/[locale]/booking/SpecialistNotOfferingNotice.tsx": { "palette-colour": 1 },
  "app/[locale]/booking/page.tsx": { "palette-colour": 11 },
  "app/[locale]/booking/pay/page.tsx": { "palette-colour": 2 },
  "app/[locale]/client/ClientAvatarMenu.tsx": {
    "palette-colour": 12,
    "text-size": 3,
    radius: 3,
    "shadow-blur": 1,
  },
  "app/[locale]/client/VerificationBanner.tsx": {
    "palette-colour": 12,
    "text-size": 4,
    radius: 2,
    spacing: 1,
  },
  "app/[locale]/client/page.tsx": {
    "palette-colour": 38,
    "text-size": 13,
    radius: 2,
    "shadow-blur": 1,
    arbitrary: 2,
    spacing: 2,
  },
  "app/[locale]/client/profile/EditProfileField.tsx": { "palette-colour": 1, "text-size": 2 },
  "app/[locale]/client/profile/email/ChangeEmailForm.tsx": { "palette-colour": 5, "text-size": 4 },
  "app/[locale]/client/profile/page.tsx": { "palette-colour": 11, "text-size": 6, radius: 1 },
  "app/[locale]/client/profile/password/ChangePasswordForm.tsx": {
    "palette-colour": 2,
    "text-size": 3,
  },
  "app/[locale]/confirm-email-change/ConfirmEmailChangeStatus.tsx": { "palette-colour": 1 },
  "app/[locale]/confirm-email-change/page.tsx": { "palette-colour": 2 },
  "app/[locale]/forgot-password/ForgotPasswordForm.tsx": { "palette-colour": 2, "text-size": 2 },
  "app/[locale]/login/page.tsx": { "palette-colour": 2, "text-size": 3 },
  "app/[locale]/page.tsx": { "palette-colour": 4, "text-size": 1 },
  "app/[locale]/register/page.tsx": { "palette-colour": 2, "text-size": 3 },
  "app/[locale]/reset-password/ResetPasswordForm.tsx": { "palette-colour": 1, "text-size": 1 },
  "app/[locale]/reset-password/page.tsx": { "palette-colour": 2 },
  "app/[locale]/reviews/ReviewsList.tsx": { "palette-colour": 15, "text-size": 4, radius: 2 },
  "app/[locale]/reviews/page.tsx": { "palette-colour": 4 },
  "app/[locale]/services/ServiceInfoPopover.tsx": { "palette-colour": 17, "text-size": 6, radius: 1 },
  "app/[locale]/services/ServiceSelectionGrid.tsx": { "palette-colour": 10, "text-size": 2, radius: 2 },
  "app/[locale]/services/page.tsx": { "palette-colour": 16, "text-size": 1, radius: 1 },
  "app/[locale]/specialists/SpecialistCard.tsx": { "palette-colour": 22, "text-size": 7, radius: 2 },
  "app/[locale]/specialists/SpecialistSelectionGrid.tsx": { "palette-colour": 6, radius: 2 },
  "app/[locale]/specialists/[id]/not-found.tsx": { "palette-colour": 2 },
  "app/[locale]/specialists/[id]/page.tsx": { "palette-colour": 6, radius: 1 },
  "app/[locale]/specialists/page.tsx": { "palette-colour": 6 },
  "app/[locale]/verify-email/VerifyEmailStatus.tsx": { "palette-colour": 1 },
  "app/[locale]/verify-email/page.tsx": { "palette-colour": 2 },
  "app/globals.css": { "css-length": 1 },
} as const satisfies ExceptionList;
