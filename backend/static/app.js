const API = "/api/v1";

let zones = [];
let selectedZoneId = null;

const zoneList = document.getElementById("zoneList");
const zoneSelect = document.getElementById("zoneSelect");
const selectedZoneName = document.getElementById("selectedZoneName");
const selectedSiteCode = document.getElementById("selectedSiteCode");

function showMessage(message, type = "info") {
    const status = document.getElementById("status");
    if (!status) return;

    status.textContent = message;
    status.dataset.type = type;
}

async function loadZones() {
    try {
        zoneList.innerHTML = "<li>Loading zones...</li>";

        const response = await fetch(`${API}/zones/`);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Unable to load zones.");
        }

        zones = Array.isArray(data) ? data : (data.zones || []);

        zoneList.innerHTML = "";
        zoneSelect.innerHTML = "";

        if (zones.length === 0) {
            zoneList.innerHTML = "<li>No monitoring zones found.</li>";
            selectedZoneId = null;
            selectedZoneName.textContent = "No zone selected";
            selectedSiteCode.textContent = "";
            updateStatistics();
            return;
        }

        zones.forEach(zone => {
            const item = document.createElement("li");
            const button = document.createElement("button");

            button.type = "button";
            button.textContent = `${zone.name} (${zone.site_code})`;

            button.addEventListener("click", () => {
                selectZone(zone.zone_id);
            });

            item.appendChild(button);
            zoneList.appendChild(item);

            const option = document.createElement("option");
            option.value = zone.zone_id;
            option.textContent = zone.name;
            zoneSelect.appendChild(option);
        });

        const selectedExists = zones.some(
            zone => zone.zone_id === selectedZoneId
        );

        if (!selectedExists) {
            selectZone(zones[0].zone_id);
        } else {
            selectZone(selectedZoneId);
        }

    } catch (error) {
        zoneList.innerHTML = "<li>Failed to load zones.</li>";
        showMessage(error.message, "error");
        console.error("Zone loading error:", error);
    }
}

function selectZone(zoneId) {
    const zone = zones.find(item => item.zone_id === zoneId);

    if (!zone) return;

    selectedZoneId = zone.zone_id;

    selectedZoneName.textContent = zone.name;
    selectedSiteCode.textContent =
        `${zone.site_code} | Minimum compliance: ${zone.min_compliance_pct}%`;

    zoneSelect.value = zone.zone_id;

    Array.from(zoneList.children).forEach((item, index) => {
        const isSelected = zones[index]?.zone_id === zoneId;
        item.classList.toggle("active", isSelected);
    });

    updateStatistics();
}

async function updateStatistics() {
    if (!selectedZoneId) return;

    try {
        const url =
            `${API}/stats?zone_id=${encodeURIComponent(selectedZoneId)}`;

        const response = await fetch(url);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Unable to load statistics.");
        }

        document.getElementById("totalInspections").textContent =
            data.total_inspections ?? 0;

        document.getElementById("averageCompliance").textContent =
            `${Number(data.average_compliance_pct ?? 0).toFixed(1)}%`;

        document.getElementById("totalViolations").textContent =
            data.total_violations ?? 0;

        document.getElementById("peakHeadcount").textContent =
            data.peak_headcount ?? 0;

    } catch (error) {
        console.error("Statistics error:", error);
        showMessage(`Statistics error: ${error.message}`, "error");
    }
}

document.getElementById("refreshZones")
    .addEventListener("click", loadZones);

document.getElementById("refreshStats")
    .addEventListener("click", updateStatistics);

zoneSelect.addEventListener("change", () => {
    selectZone(zoneSelect.value);
});

// Inspection and history functionality will be implemented next.

loadZones();

// ==========================================
// ADD MONITORING ZONE
// ==========================================

const zoneModal = document.getElementById("zoneModal");
const addZoneButton = document.getElementById("addZoneButton");
const closeZoneModal = document.getElementById("closeZoneModal");
const zoneForm = document.getElementById("zoneForm");
const zoneFormMessage = document.getElementById("zoneFormMessage");

addZoneButton.addEventListener("click", () => {
    zoneFormMessage.textContent = "";
    zoneModal.showModal();
});

closeZoneModal.addEventListener("click", () => {
    zoneModal.close();
});

zoneForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    zoneFormMessage.textContent = "";

    const name = document.getElementById("zoneName").value.trim();
    const siteCode = document.getElementById("siteCode").value.trim();
    const minimumCompliance = Number(
        document.getElementById("minimumCompliance").value
    );

    if (!name || !siteCode) {
        zoneFormMessage.textContent =
            "Please enter both zone name and site code.";
        return;
    }

    if (
        !Number.isFinite(minimumCompliance) ||
        minimumCompliance < 50 ||
        minimumCompliance > 100
    ) {
        zoneFormMessage.textContent =
            "Minimum compliance must be between 50 and 100.";
        return;
    }

    const submitButton = zoneForm.querySelector(
        'button[type="submit"]'
    );

    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = "Creating...";
    }

    try {
        const response = await fetch(`${API}/zones/`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                name: name,
                site_code: siteCode,
                min_compliance_pct: minimumCompliance
            })
        });

        const result = await response.json();

        if (!response.ok) {
            const detail = result.detail;

            throw new Error(
                typeof detail === "string"
                    ? detail
                    : "Could not create zone. Check the entered details."
            );
        }

        zoneForm.reset();
        zoneModal.close();

        await loadZones();

        const createdZone = zones.find(
            zone => zone.site_code === siteCode
        );

        if (createdZone) {
            selectZone(createdZone.zone_id);
        }

        showMessage("Monitoring zone created successfully.", "success");

    } catch (error) {
        zoneFormMessage.textContent = error.message;
        console.error("Create zone error:", error);

    } finally {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.textContent = "Create Zone";
        }
    }
});

// ==========================================
// IMAGE UPLOAD VALIDATION AND PREVIEW
// ==========================================

const imageFile = document.getElementById("imageFile");
const inspectButton = document.getElementById("inspectButton");
const originalPreview = document.getElementById("originalPreview");
const annotatedPreview = document.getElementById("annotatedPreview");

let selectedImageFile = null;
let originalImageUrl = null;

inspectButton.disabled = true;

imageFile.addEventListener("change", () => {
    const file = imageFile.files[0];

    selectedImageFile = null;
    inspectButton.disabled = true;

    if (originalImageUrl) {
        URL.revokeObjectURL(originalImageUrl);
        originalImageUrl = null;
    }

    originalPreview.removeAttribute("src");
    annotatedPreview.removeAttribute("src");

    if (!file) {
        showMessage("Select a zone and upload an image.");
        return;
    }

    const allowedTypes = ["image/jpeg", "image/png"];
    const maxSize = 5 * 1024 * 1024;

    if (!allowedTypes.includes(file.type)) {
        imageFile.value = "";
        showMessage("Invalid file. Please select a JPEG or PNG image.", "error");
        return;
    }

    if (file.size > maxSize) {
        imageFile.value = "";
        showMessage("Image exceeds the 5 MB size limit.", "error");
        return;
    }

    selectedImageFile = file;
    originalImageUrl = URL.createObjectURL(file);

    originalPreview.src = originalImageUrl;

    inspectButton.disabled = !selectedZoneId;

    showMessage(
        `Image selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`,
        "success"
    );
});

// ==========================================
// RUN PPE INSPECTION
// ==========================================

inspectButton.addEventListener("click", async () => {
    if (!selectedZoneId) {
        showMessage("Please select a monitoring zone.", "error");
        return;
    }

    if (!selectedImageFile) {
        showMessage("Please upload a valid JPEG or PNG image.", "error");
        return;
    }

    const formData = new FormData();
    formData.append("file", selectedImageFile);

    inspectButton.disabled = true;
    inspectButton.textContent = "Analyzing...";

    showMessage("Inspection in progress. Please wait...");

    try {
        const response = await fetch(
            `${API}/zones/${encodeURIComponent(selectedZoneId)}/inspect`,
            {
                method: "POST",
                body: formData
            }
        );

        const result = await response.json();

        if (!response.ok) {
            const detail = result.detail;
            throw new Error(
                typeof detail === "string"
                    ? detail
                    : "Inspection failed. Check the image and zone."
            );
        }

        showMessage(
            `Inspection completed. Status: ${result.status || result.zone_status || "Processed"}`,
            "success"
        );

        if (result.annotated_image_url) {
            annotatedPreview.src = result.annotated_image_url;
        } else if (result.inspection_id || result.id) {
            const inspectionId = result.inspection_id || result.id;

            annotatedPreview.src =
                `${API}/inspections/${encodeURIComponent(inspectionId)}/annotated`;
        }

        await updateStatistics();

        if (typeof loadHistory === "function") {
            await loadHistory();
        }

    } catch (error) {
        showMessage(error.message, "error");
        console.error("Inspection error:", error);

    } finally {
        inspectButton.textContent = "Run Inspection";
        inspectButton.disabled = !selectedImageFile || !selectedZoneId;
    }
});

// ==========================================
// INSPECTION HISTORY AND PAGINATION
// ==========================================

let historyPage = 1;
let historyTotalPages = 1;

const historyContainer = document.getElementById("history");
const previousPageButton = document.getElementById("previousPage");
const nextPageButton = document.getElementById("nextPage");
const pageInfo = document.getElementById("pageInfo");
const loadHistoryButton = document.getElementById("loadHistory");

async function loadHistory() {
    if (!selectedZoneId) {
        historyContainer.textContent = "Select a zone to view inspection history.";
        return;
    }

    historyContainer.textContent = "Loading inspection history...";

    try {
        const url =
            `${API}/zones/${encodeURIComponent(selectedZoneId)}/inspections` +
            `?page=${historyPage}&page_size=5`;

        const response = await fetch(url);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Unable to load inspection history.");
        }

        const inspections = data.inspections || [];

        historyTotalPages = data.total_pages || 1;

        historyContainer.innerHTML = "";

        if (inspections.length === 0) {
            historyContainer.textContent = "No inspections found for this zone.";
        }

        inspections.forEach(inspection => {
            const card = document.createElement("div");
            card.className = "history-item";

            const heading = document.createElement("h3");
            heading.textContent = `Inspection ${inspection.inspection_id}`;

            const date = document.createElement("p");
            date.textContent =
                `Date: ${new Date(inspection.created_at).toLocaleString()}`;

            const status = document.createElement("p");
            status.textContent = `Status: ${inspection.status}`;

            const people = document.createElement("p");
            people.textContent = `Workers detected: ${inspection.total_people}`;

            const compliance = document.createElement("p");
            compliance.textContent =
                `Compliance: ${Number(inspection.compliance_pct || 0).toFixed(1)}%`;

            const detection = document.createElement("p");
            detection.textContent =
                `Compliant: ${inspection.compliant_count || 0} | ` +
                `No helmet: ${inspection.no_helmet_count || 0} | ` +
                `Uncertain: ${inspection.uncertain_count || 0}`;

            const viewButton = document.createElement("button");
            viewButton.type = "button";
            viewButton.textContent = "View Annotated Image";

            viewButton.addEventListener("click", () => {
                const inspectionId = encodeURIComponent(
                    inspection.inspection_id
                );

                annotatedPreview.src =
                    `${API}/inspections/${inspectionId}/annotated`;

                annotatedPreview.scrollIntoView({
                    behavior: "smooth",
                    block: "center"
                });

                showMessage(
                    `Showing annotated image for inspection ${inspection.inspection_id}`
                );
            });

            card.append(
                heading,
                date,
                status,
                people,
                compliance,
                detection,
                viewButton
            );

            historyContainer.appendChild(card);
        });

        pageInfo.textContent =
            `Page ${historyPage} of ${historyTotalPages} (${data.total} inspections)`;

        previousPageButton.disabled = historyPage <= 1;
        nextPageButton.disabled = historyPage >= historyTotalPages;

    } catch (error) {
        historyContainer.textContent = error.message;
        console.error("History loading error:", error);
    }
}

loadHistoryButton.addEventListener("click", () => {
    historyPage = 1;
    loadHistory();
});

previousPageButton.addEventListener("click", () => {
    if (historyPage > 1) {
        historyPage--;
        loadHistory();
    }
});

nextPageButton.addEventListener("click", () => {
    if (historyPage < historyTotalPages) {
        historyPage++;
        loadHistory();
    }
});

// Reload history automatically whenever the selected zone changes.
const originalSelectZone = selectZone;

selectZone = function(zoneId) {
    originalSelectZone(zoneId);
    historyPage = 1;
    loadHistory();
};

// Load initial history.
loadHistory();
