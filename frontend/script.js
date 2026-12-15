const API_BASE =
    window.location.protocol.startsWith("http") && window.location.port === "8000"
        ? ""
        : "http://127.0.0.1:8000";

const expenseForm = document.getElementById("expenseForm");
const expenseFormHeading = document.getElementById("expense-form-heading");
const expenseSubmitBtn = document.getElementById("expenseSubmitBtn");
const cancelEditBtn = document.getElementById("cancelEditBtn");
const tableBody = document.getElementById("expenseTableBody");

const budgetForm = document.getElementById("budgetForm");
const budgetMonthInput = document.getElementById("budgetMonth");
const budgetAmountInput = document.getElementById("budgetAmountInput");
const budgetSubmitBtn = document.getElementById("budgetSubmitBtn");

const filterMonthInput = document.getElementById("filterMonth");
const clearFilterBtn = document.getElementById("clearFilterBtn");
const refreshInsightBtn = document.getElementById("refreshInsightBtn");
const statusBanner = document.getElementById("statusBanner");

let editingExpenseId = null;

function getTodayDateString() {
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    const day = String(now.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function getCurrentMonthString() {
    return getTodayDateString().slice(0, 7);
}

function formatCurrency(value) {
    const numeric = Number(value) || 0;
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
    }).format(numeric);
}

function showStatus(message, type = "success") {
    statusBanner.textContent = message;
    statusBanner.className = `status-banner is-${type}`;
    statusBanner.hidden = false;
}

function clearStatus() {
    statusBanner.hidden = true;
    statusBanner.textContent = "";
}

async function apiFetch(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, options);
    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }

    if (!response.ok) {
        const detail =
            data && typeof data.detail === "string"
                ? data.detail
                : `Request failed with status ${response.status}`;
        throw new Error(detail);
    }

    return data;
}

// ====================
// ACCESSIBLE VALIDATION
// ====================

function linkError(control, showError) {
    const errorId = control.dataset.error;
    if (!errorId) return;
    const ids = (control.getAttribute("aria-describedby") || "")
        .split(/\s+/)
        .filter((id) => id && id !== errorId);
    if (showError) ids.push(errorId);
    if (ids.length) {
        control.setAttribute("aria-describedby", ids.join(" "));
    } else {
        control.removeAttribute("aria-describedby");
    }
}

function setupValidation(form) {
    const supportsUserInvalid = CSS.supports("selector(:user-invalid)");
    const dirtyControls = new WeakMap();

    const syncControl = (control, forceShow = false) => {
        if (!control.matches?.("input, select")) return;
        const isValid = control.checkValidity();

        if (!supportsUserInvalid) {
            if (forceShow || dirtyControls.get(control)?.blurred) {
                control.classList.toggle("user-invalid-fallback", !isValid);
                control.classList.toggle("user-valid-fallback", isValid);
            }
        }

        const shouldFlag = supportsUserInvalid
            ? control.matches(":user-invalid")
            : control.classList.contains("user-invalid-fallback");

        control.setAttribute("aria-invalid", shouldFlag ? "true" : "false");
        linkError(control, shouldFlag);
    };

    form.addEventListener(
        "blur",
        (event) => {
            const control = event.target;
            if (!control.matches?.("input, select")) return;
            const state = dirtyControls.get(control) || { interacted: false, blurred: false };
            state.blurred = true;
            dirtyControls.set(control, state);
            if (state.interacted) syncControl(control, true);
        },
        true
    );

    form.addEventListener("input", (event) => {
        const control = event.target;
        if (!control.matches?.("input, select")) return;
        const state = dirtyControls.get(control) || { interacted: false, blurred: false };
        state.interacted = true;
        dirtyControls.set(control, state);
        if (control.getAttribute("aria-invalid") === "true" || state.blurred) {
            syncControl(control);
        }
    });

    form.addEventListener("change", (event) => {
        const control = event.target;
        if (!control.matches?.("input, select")) return;
        const state = dirtyControls.get(control) || { interacted: false, blurred: false };
        state.interacted = true;
        state.blurred = true;
        dirtyControls.set(control, state);
        syncControl(control, true);
    });

    form.addEventListener("reset", () => {
        requestAnimationFrame(() => {
            form.querySelectorAll("input, select").forEach((control) => {
                dirtyControls.delete(control);
                control.classList.remove("user-invalid-fallback", "user-valid-fallback");
                control.setAttribute("aria-invalid", "false");
                linkError(control, false);
            });
        });
    });

    return {
        validateAll() {
            let firstInvalid = null;
            form.querySelectorAll("input, select").forEach((control) => {
                const state = { interacted: true, blurred: true };
                dirtyControls.set(control, state);
                const valid = control.checkValidity();
                if (!supportsUserInvalid) {
                    control.classList.toggle("user-invalid-fallback", !valid);
                    control.classList.toggle("user-valid-fallback", valid);
                }
                control.setAttribute("aria-invalid", valid ? "false" : "true");
                linkError(control, !valid);
                if (!valid && !firstInvalid) {
                    firstInvalid = control;
                }
            });
            if (firstInvalid) {
                firstInvalid.focus();
                return false;
            }
            return true;
        },
    };
}

const expenseValidator = setupValidation(expenseForm);
const budgetValidator = setupValidation(budgetForm);

// ====================
// EDIT MODE HELPERS
// ====================

function exitEditMode() {
    editingExpenseId = null;
    expenseFormHeading.textContent = "Add Expense";
    expenseSubmitBtn.textContent = "Add Expense";
    cancelEditBtn.hidden = true;
    expenseForm.reset();
    document.getElementById("date").value = getTodayDateString();
}

cancelEditBtn.addEventListener("click", () => {
    exitEditMode();
    clearStatus();
});

// ====================
// ADD / EDIT EXPENSE
// ====================

expenseForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearStatus();

    if (!expenseValidator.validateAll()) {
        return;
    }

    const amount = Number(document.getElementById("amount").value);
    const category = document.getElementById("category").value;
    const description = document.getElementById("description").value.trim();
    const date = document.getElementById("date").value;

    if (!description) {
        showStatus("Description cannot be blank.", "error");
        return;
    }

    const expense = { amount, category, description, date };
    const isEditing = editingExpenseId !== null;

    expenseSubmitBtn.disabled = true;
    expenseSubmitBtn.textContent = isEditing ? "Saving..." : "Adding...";

    try {
        if (isEditing) {
            await apiFetch(`/expenses/${editingExpenseId}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(expense),
            });
            showStatus("Expense updated successfully.", "success");
        } else {
            await apiFetch("/expenses", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(expense),
            });
            showStatus("Expense added successfully.", "success");
        }

        exitEditMode();
        await refreshDashboard({ includeInsight: true });
    } catch (error) {
        showStatus(error.message, "error");
    } finally {
        expenseSubmitBtn.disabled = false;
        expenseSubmitBtn.textContent = editingExpenseId !== null ? "Save Changes" : "Add Expense";
    }
});

// ====================
// MONTHLY BUDGET FORM
// ====================

budgetForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearStatus();

    if (!budgetValidator.validateAll()) {
        return;
    }

    const month = budgetMonthInput.value;
    const amount = Number(budgetAmountInput.value);

    budgetSubmitBtn.disabled = true;
    budgetSubmitBtn.textContent = "Saving...";

    try {
        await apiFetch("/budget", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ month, amount }),
        });
        showStatus(`Budget saved for ${month}.`, "success");
        await loadBudgetAnalytics();
    } catch (error) {
        showStatus(error.message, "error");
    } finally {
        budgetSubmitBtn.disabled = false;
        budgetSubmitBtn.textContent = "Save Budget";
    }
});

budgetMonthInput.addEventListener("change", () => {
    loadBudgetAnalytics();
});

// ====================
// LOAD EXPENSES
// ====================

async function loadExpenses() {
    const selectedMonth = filterMonthInput.value;
    const query = selectedMonth ? `?month=${encodeURIComponent(selectedMonth)}` : "";

    try {
        const expenses = await apiFetch(`/expenses${query}`);
        tableBody.innerHTML = "";

        if (expenses.length === 0) {
            const emptyRow = document.createElement("tr");
            const emptyCell = document.createElement("td");
            emptyCell.colSpan = 5;
            emptyCell.className = "empty-cell muted-empty";
            emptyCell.textContent = selectedMonth
                ? `No expenses recorded for ${selectedMonth}.`
                : "No expenses recorded yet. Add your first expense above.";
            emptyRow.appendChild(emptyCell);
            tableBody.appendChild(emptyRow);
            return;
        }

        expenses.forEach((expense) => {
            const row = document.createElement("tr");

            const amountCell = document.createElement("td");
            amountCell.dataset.label = "Amount";
            amountCell.textContent = formatCurrency(expense.amount);

            const categoryCell = document.createElement("td");
            categoryCell.dataset.label = "Category";
            categoryCell.textContent = expense.category;

            const descCell = document.createElement("td");
            descCell.dataset.label = "Description";
            descCell.textContent = expense.description;

            const dateCell = document.createElement("td");
            dateCell.dataset.label = "Date";
            dateCell.textContent = expense.date;

            const actionsCell = document.createElement("td");
            actionsCell.dataset.label = "Actions";
            actionsCell.className = "actions-cell";

            const editButton = document.createElement("button");
            editButton.type = "button";
            editButton.className = "btn-secondary";
            editButton.textContent = "Edit";
            editButton.addEventListener("click", () => {
                editingExpenseId = expense.id;
                expenseFormHeading.textContent = "Edit Expense";
                expenseSubmitBtn.textContent = "Save Changes";
                cancelEditBtn.hidden = false;

                document.getElementById("amount").value = expense.amount;
                document.getElementById("category").value = expense.category;
                document.getElementById("description").value = expense.description;
                document.getElementById("date").value = expense.date;
                document.getElementById("amount").focus();
            });

            const deleteButton = document.createElement("button");
            deleteButton.type = "button";
            deleteButton.className = "btn-danger";
            deleteButton.textContent = "Delete";
            deleteButton.addEventListener("click", async () => {
                deleteButton.disabled = true;
                try {
                    await apiFetch(`/expenses/${expense.id}`, { method: "DELETE" });
                    if (editingExpenseId === expense.id) {
                        exitEditMode();
                    }
                    showStatus("Expense deleted.", "success");
                    await refreshDashboard({ includeInsight: true });
                } catch (error) {
                    showStatus(error.message, "error");
                    deleteButton.disabled = false;
                }
            });

            actionsCell.append(editButton, deleteButton);
            row.append(amountCell, categoryCell, descCell, dateCell, actionsCell);
            tableBody.appendChild(row);
        });
    } catch (error) {
        showStatus(`Could not load expenses: ${error.message}`, "error");
    }
}

// ====================
// ANALYTICS & CHARTS
// ====================

async function loadTotalSpending() {
    try {
        const data = await apiFetch("/analytics/total");
        document.getElementById("totalSpending").textContent = formatCurrency(data.total);
    } catch (error) {
        showStatus(`Could not load total spending: ${error.message}`, "error");
    }
}

function renderCategoryChart(categories) {
    const canvas = document.getElementById("categoryChart");
    if (!canvas) return;

    const dpr = window.devicePixelRatio || 1;
    const width = 420;
    const barHeight = 28;
    const gap = 14;
    const padding = 16;
    const height = categories.length
        ? padding * 2 + categories.length * (barHeight + gap) - gap
        : 100;

    canvas.width = width * dpr;
    canvas.height = height * dpr;
    canvas.style.aspectRatio = `${width} / ${height}`;

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    if (!categories.length) {
        ctx.fillStyle = "#6b7280";
        ctx.font = "14px system-ui, sans-serif";
        ctx.fillText("No category data to chart yet.", padding, 52);
        return;
    }

    const palette = ["#0b57d0", "#137333", "#b06000", "#8430ce", "#c5221f", "#007b83"];
    const maxTotal = Math.max(...categories.map((c) => Number(c.total) || 0), 1);
    const labelWidth = 96;
    const amountWidth = 84;
    const maxBarWidth = width - padding * 2 - labelWidth - amountWidth;

    categories.forEach((item, index) => {
        const y = padding + index * (barHeight + gap);
        const total = Number(item.total) || 0;
        const barWidth = Math.max(4, (total / maxTotal) * maxBarWidth);

        ctx.fillStyle = "#111827";
        ctx.font = "600 13px system-ui, sans-serif";
        ctx.textBaseline = "middle";
        ctx.fillText(item.category.slice(0, 12), padding, y + barHeight / 2);

        ctx.fillStyle = "#e5e7eb";
        ctx.fillRect(padding + labelWidth, y + 4, maxBarWidth, barHeight - 8);

        ctx.fillStyle = palette[index % palette.length];
        ctx.fillRect(padding + labelWidth, y + 4, barWidth, barHeight - 8);

        ctx.fillStyle = "#374151";
        ctx.font = "500 12px system-ui, sans-serif";
        ctx.fillText(
            formatCurrency(total),
            padding + labelWidth + maxBarWidth + 8,
            y + barHeight / 2
        );
    });
}

async function loadCategorySpending() {
    try {
        const categories = await apiFetch("/analytics/category");
        const container = document.getElementById("categorySpending");
        container.innerHTML = "";

        renderCategoryChart(categories);

        if (categories.length === 0) {
            const empty = document.createElement("p");
            empty.className = "muted-empty";
            empty.textContent = "No category spending recorded yet.";
            container.appendChild(empty);
            return;
        }

        categories.forEach((category) => {
            const row = document.createElement("p");
            const nameSpan = document.createElement("span");
            nameSpan.textContent = category.category;
            const amountSpan = document.createElement("strong");
            amountSpan.textContent = formatCurrency(category.total);
            row.append(nameSpan, amountSpan);
            container.appendChild(row);
        });
    } catch (error) {
        showStatus(`Could not load category spending: ${error.message}`, "error");
    }
}

async function loadMonthlySpending() {
    try {
        const months = await apiFetch("/analytics/monthly");
        const container = document.getElementById("monthlySpending");
        container.innerHTML = "";

        if (months.length === 0) {
            const empty = document.createElement("p");
            empty.className = "muted-empty";
            empty.textContent = "No monthly spending recorded yet.";
            container.appendChild(empty);
            return;
        }

        months.forEach((month) => {
            const row = document.createElement("p");
            const monthSpan = document.createElement("span");
            monthSpan.textContent = month.month;
            const amountSpan = document.createElement("strong");
            amountSpan.textContent = formatCurrency(month.total);
            row.append(monthSpan, amountSpan);
            container.appendChild(row);
        });
    } catch (error) {
        showStatus(`Could not load monthly spending: ${error.message}`, "error");
    }
}

async function loadBudgetAnalytics() {
    const selectedMonth = budgetMonthInput.value;
    const query = selectedMonth ? `?month=${encodeURIComponent(selectedMonth)}` : "";

    try {
        const data = await apiFetch(`/analytics/budget${query}`);
        document.getElementById("budgetMonthLabel").textContent = data.has_budget
            ? `Month: ${data.month}`
            : `Month: ${data.month} (No budget set)`;

        document.getElementById("budgetAmount").textContent = formatCurrency(data.budget);
        document.getElementById("spentAmount").textContent = formatCurrency(data.spent);

        const remainingEl = document.getElementById("remainingAmount");
        remainingEl.textContent = formatCurrency(data.remaining);
        remainingEl.classList.toggle("is-negative", data.remaining < 0);
        remainingEl.classList.toggle("is-positive", data.has_budget && data.remaining >= 0);

        if (data.has_budget && (!budgetAmountInput.value || document.activeElement !== budgetAmountInput)) {
            budgetAmountInput.value = data.budget;
        }
    } catch (error) {
        showStatus(`Could not load budget analytics: ${error.message}`, "error");
    }
}

// ====================
// AI INSIGHT
// ====================

async function loadAIInsight() {
    const insightEl = document.getElementById("aiInsight");
    insightEl.textContent = "Generating AI insight...";
    refreshInsightBtn.disabled = true;

    try {
        const data = await apiFetch("/ai-insight");
        insightEl.textContent = data.insight;
    } catch (error) {
        insightEl.textContent = `AI insight unavailable: ${error.message}`;
    } finally {
        refreshInsightBtn.disabled = false;
    }
}

refreshInsightBtn.addEventListener("click", () => {
    loadAIInsight();
});

filterMonthInput.addEventListener("change", () => {
    loadExpenses();
});

clearFilterBtn.addEventListener("click", () => {
    filterMonthInput.value = "";
    loadExpenses();
});

async function refreshDashboard({ includeInsight = false } = {}) {
    await Promise.all([
        loadExpenses(),
        loadTotalSpending(),
        loadCategorySpending(),
        loadMonthlySpending(),
        loadBudgetAnalytics(),
    ]);
    if (includeInsight) {
        await loadAIInsight();
    }
}

// ====================
// INITIAL LOAD
// ====================

document.getElementById("date").value = getTodayDateString();
budgetMonthInput.value = getCurrentMonthString();

refreshDashboard({ includeInsight: true });