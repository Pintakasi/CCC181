// Served at /static/js/main.js and linked from templates/base.html.
console.log("ClinicQ starter app loaded");

const joinForm = document.getElementById("join-form");
if (joinForm) {
  joinForm.addEventListener("submit", (event) => {
    setTimeout(() => {
      if (event.defaultPrevented) return;

      const button = joinForm.querySelector('button[type="submit"]');
      if (button) {
        button.disabled = true;
        button.textContent = "Getting your ticket…";
      }
    }, 0);
  });
}

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});

document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((element) => {
  bootstrap.Tooltip.getOrCreateInstance(element);
});

const ticketDetailsModal = document.getElementById("ticket-details-modal");
if (ticketDetailsModal) {
  const modal = bootstrap.Modal.getOrCreateInstance(ticketDetailsModal);
  const modalBody = document.getElementById("ticket-details-body");
  const ticketCode = document.getElementById("ticket-details-code");
  const ticketStatus = document.getElementById("ticket-details-status");
  const ticketSubmitted = document.getElementById("ticket-details-submitted");

  const sectionLabel = (label) => {
    const heading = document.createElement("h3");
    heading.className = "ticket-section-label text-uppercase text-secondary fw-semibold mb-2";
    heading.textContent = label;
    return heading;
  };

  const addContact = (container, label, value, hrefPrefix) => {
    const item = document.createElement("div");
    item.className = "d-flex flex-wrap align-items-center justify-content-between gap-2";

    const heading = document.createElement("span");
    heading.className = "small text-body-secondary";
    heading.textContent = label;
    item.append(heading);

    if (!value) {
      const missing = document.createElement("span");
      missing.className = "small text-body-secondary fst-italic";
      missing.textContent = "Not provided";
      item.append(missing);
      container.append(item);
      return;
    }

    const valueGroup = document.createElement("div");
    valueGroup.className = "d-flex flex-wrap align-items-center gap-2";

    const link = document.createElement("a");
    link.className = "ticket-contact-link";
    link.href = `${hrefPrefix}${value}`;
    link.textContent = value;
    if (hrefPrefix === "mailto:") link.classList.add("text-break");
    valueGroup.append(link);

    if (hrefPrefix === "mailto:") {
      const copyButton = document.createElement("button");
      copyButton.type = "button";
      copyButton.className = "btn btn-sm btn-outline-secondary";
      copyButton.textContent = "Copy";
      copyButton.setAttribute("aria-label", `Copy email address ${value}`);
      copyButton.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(value);
          copyButton.textContent = "Copied";
          window.setTimeout(() => {
            copyButton.textContent = "Copy";
          }, 1600);
        } catch (error) {
          console.error("Could not copy the contact email.", error);
          copyButton.textContent = "Copy failed";
        }
      });
      valueGroup.append(copyButton);
    }

    item.append(valueGroup);
    container.append(item);
  };

  const showTicketDetails = async (row) => {
    ticketCode.textContent = "…";
    ticketStatus.textContent = "Loading";
    ticketStatus.className = "badge rounded-pill bg-secondary-subtle text-secondary-emphasis";
    ticketSubmitted.textContent = "Loading ticket details…";
    modalBody.replaceChildren(
      Object.assign(document.createElement("p"), {
        className: "mb-0 text-body-secondary",
        textContent: "Loading ticket details…",
      }),
    );
    modal.show();

    try {
      const response = await fetch(row.dataset.ticketDetailsUrl);
      if (!response.ok) {
        throw new Error(`Ticket details request failed (${response.status}).`);
      }

      const details = await response.json();
      const content = document.createDocumentFragment();
      const statusClasses = {
        waiting: ["Open", "bg-warning-subtle text-warning-emphasis"],
        called: ["Called", "bg-primary-subtle text-primary-emphasis"],
        completed: ["Completed", "bg-success-subtle text-success-emphasis"],
        no_show: ["No-show", "bg-secondary-subtle text-secondary-emphasis"],
        left: ["Left queue", "bg-secondary-subtle text-secondary-emphasis"],
      };
      const [statusLabel, statusClass] = statusClasses[details.status]
        || [details.status, "bg-secondary-subtle text-secondary-emphasis"];
      ticketCode.textContent = `#${details.ticket_code}`;
      ticketStatus.textContent = statusLabel;
      ticketStatus.className = `badge rounded-pill ${statusClass}`;

      const submittedDate = new Date(details.created_at);
      ticketSubmitted.textContent = Number.isNaN(submittedDate.getTime())
        ? "Submission time unavailable"
        : `Submitted ${new Intl.DateTimeFormat(undefined, {
          dateStyle: "medium",
          timeStyle: "short",
        }).format(submittedDate)}`;

      const messageSection = document.createElement("section");
      messageSection.className = "mb-4";
      messageSection.append(sectionLabel("Message"));
      const messageBox = document.createElement("div");
      messageBox.className = "bg-light border rounded-3 p-3 text-dark ticket-message";
      messageBox.textContent = details.description || "No message provided.";
      messageSection.append(messageBox);
      content.append(messageSection);

      const contactSection = document.createElement("section");
      contactSection.className = "mb-4";
      contactSection.append(sectionLabel("Contact details"));
      const contactCard = document.createElement("div");
      contactCard.className = "card border rounded-3";
      const contactList = document.createElement("div");
      contactList.className = "card-body d-grid gap-3";
      addContact(contactList, "Email", details.contact.email, "mailto:");
      addContact(contactList, "Phone", details.contact.phone_number, "tel:");
      contactCard.append(contactList);
      contactSection.append(contactCard);
      content.append(contactSection);

      const photosSection = document.createElement("section");
      photosSection.append(sectionLabel("Device photos"));

      if (details.photos.length) {
        const photosGrid = document.createElement("div");
        photosGrid.className = "row g-3";
        details.photos.forEach((photo, index) => {
          const column = document.createElement("div");
          column.className = "col-12 col-sm-6";
          const frame = document.createElement("a");
          frame.className = "ticket-photo-frame ratio ratio-4x3 bg-dark-subtle rounded-3 border p-2";
          frame.href = photo.url;
          frame.target = "_blank";
          frame.rel = "noopener";
          frame.setAttribute("aria-label", `Open device photo ${index + 1} at full size in a new tab`);
          const image = document.createElement("img");
          image.src = photo.url;
          image.alt = `Uploaded device photo ${index + 1} for ticket ${details.ticket_code}`;
          image.className = "ticket-photo-preview rounded-2";
          const enlargeLabel = document.createElement("span");
          enlargeLabel.className = "ticket-photo-hint badge rounded-pill text-bg-dark";
          enlargeLabel.textContent = "Click to enlarge";
          frame.append(image, enlargeLabel);
          column.append(frame);
          photosGrid.append(column);
        });
        photosSection.append(photosGrid);
      } else {
        const noPhotos = document.createElement("p");
        noPhotos.className = "mb-0";
        noPhotos.textContent = "No photos uploaded.";
        photosSection.append(noPhotos);
      }

      content.append(photosSection);
      modalBody.replaceChildren(content);
      modalBody.scrollTop = 0;
    } catch (error) {
      console.error("Could not load ticket details.", error);
      const errorMessage = document.createElement("p");
      errorMessage.className = "alert alert-danger mb-0";
      errorMessage.setAttribute("role", "alert");
      errorMessage.textContent = "Ticket details could not be loaded. Please try again.";
      ticketCode.textContent = "—";
      ticketStatus.textContent = "Unavailable";
      ticketStatus.className = "badge rounded-pill bg-secondary-subtle text-secondary-emphasis";
      ticketSubmitted.textContent = "Ticket information could not be loaded.";
      modalBody.replaceChildren(errorMessage);
      modalBody.scrollTop = 0;
    }
  };

  document.querySelectorAll(".staff-queue-row").forEach((row) => {
    row.addEventListener("click", (event) => {
      if (event.target.closest("a, button, form, input, select, textarea, label")) return;
      showTicketDetails(row);
    });
    row.addEventListener("keydown", (event) => {
      if (event.target !== row || !["Enter", " "].includes(event.key)) return;
      event.preventDefault();
      showTicketDetails(row);
    });
  });
}
