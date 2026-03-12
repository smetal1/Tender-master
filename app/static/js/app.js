/* AI Tender Management System - Frontend JS */

document.addEventListener('DOMContentLoaded', function () {
    // Auto-submit filter forms on change
    document.querySelectorAll('.filters select').forEach(function (el) {
        el.addEventListener('change', function () {
            this.closest('form').submit();
        });
    });

    // Confirm before submission
    document.querySelectorAll('form[data-confirm]').forEach(function (form) {
        form.addEventListener('submit', function (e) {
            if (!confirm(form.dataset.confirm)) {
                e.preventDefault();
            }
        });
    });

    // Auto-dismiss alerts after 10s
    document.querySelectorAll('.auto-dismiss').forEach(function (el) {
        setTimeout(function () {
            el.style.opacity = '0';
            setTimeout(function () { el.remove(); }, 300);
        }, 10000);
    });
});

// Format currency values
function formatCurrency(amount, currency) {
    currency = currency || 'INR';
    if (!amount) return 'N/A';
    return new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency: currency,
        maximumFractionDigits: 0
    }).format(amount);
}

// Format dates
function formatDate(dateStr) {
    if (!dateStr) return 'N/A';
    var d = new Date(dateStr);
    return d.toLocaleDateString('en-IN', {
        day: '2-digit', month: 'short', year: 'numeric'
    });
}

// Days remaining
function daysRemaining(deadline) {
    if (!deadline) return 'N/A';
    var now = new Date();
    var end = new Date(deadline);
    var diff = Math.ceil((end - now) / (1000 * 60 * 60 * 24));
    if (diff < 0) return 'Closed';
    if (diff === 0) return 'Today';
    if (diff === 1) return '1 day';
    return diff + ' days';
}
