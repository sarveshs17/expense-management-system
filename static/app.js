// API Helper Functions
const API = {
    async get(url) {
        const response = await fetch(url, {
            method: 'GET',
            headers: { 'Content-Type': 'application/json' }
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || 'API request failed');
        }
        return response.json();
    },
    
    async post(url, data) {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || 'API request failed');
        }
        return response.json();
    },
    
    async put(url, data) {
        const response = await fetch(url, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || 'API request failed');
        }
        return response.json();
    },
    
    async delete(url) {
        const response = await fetch(url, {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' }
        });
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || 'API request failed');
        }
        return response.json();
    }
};

// Device detection removed - biometric and laptop detection features removed

// UI Helpers
function showAlert(message, type = 'info') {
    const alert = document.createElement('div');
    alert.className = `alert alert-${type}`;
    alert.innerHTML = `<span>${message}</span>`;
    
    const container = document.querySelector('.container') || document.body;
    container.insertBefore(alert, container.firstChild);
    
    setTimeout(() => alert.remove(), 5000);
}

function showError(message) {
    showAlert(message, 'error');
}

function showSuccess(message) {
    showAlert(message, 'success');
}

function formatCurrency(amount) {
    return '₹' + parseFloat(amount).toFixed(2);
}

function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-IN');
}

// Tab Switching
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const tabName = e.target.dataset.tab;
            
            // Remove active from all
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            
            // Add active to clicked
            e.target.classList.add('active');
            document.getElementById(tabName).classList.add('active');
        });
    });
    
    // Modal close buttons
    document.querySelectorAll('.modal-close').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.target.closest('.modal').classList.remove('active');
        });
    });
    
    // Modal backdrop click
    document.querySelectorAll('.modal').forEach(modal => {
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                modal.classList.remove('active');
            }
        });
    });
});

function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.add('active');
}

function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.remove('active');
}

// Auth
async function handleLogin(e) {
    e.preventDefault();
    const username = document.getElementById('login-username').value;
    const password = document.getElementById('login-password').value;
    
    try {
        const result = await API.post('/api/login', { username, password });
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess('Login successful!');
            setTimeout(() => {
                window.location.href = '/dashboard';
            }, 1000);
        }
    } catch (e) {
        showError('Login failed: ' + e.message);
    }
}

async function handleRegister(e) {
    e.preventDefault();
    const username = document.getElementById('register-username').value;
    const password = document.getElementById('register-password').value;
    const confirm = document.getElementById('register-confirm').value;
    
    if (password !== confirm) {
        showError('Passwords do not match');
        return;
    }
    
    if (password.length < 6) {
        showError('Password must be at least 6 characters');
        return;
    }
    
    try {
        const result = await API.post('/api/register', { username, password, confirm_password: confirm });
        
        if (result.error) {
            showError(result.error);
            return;
        }
        
        showSuccess('✅ Registration successful!');
        
        // Auto-login after registration
        try {
            const loginResult = await API.post('/api/login', { username, password });
            if (loginResult.success) {
                setTimeout(() => {
                    window.location.href = '/dashboard';
                }, 1000);
            } else {
                showError(loginResult.error || 'Login failed');
            }
        } catch (loginErr) {
            console.error('[REGISTER] Auto-login error:', loginErr);
            showError('Login failed: ' + loginErr.message);
        }
    } catch (e) {
        showError('Registration failed: ' + e.message);
    }
}

async function handleLogout() {
    try {
        await API.post('/api/logout', {});
        window.location.href = '/auth';
    } catch (e) {
        showError('Logout failed: ' + e.message);
    }
}

// Dashboard
async function loadDashboardStats() {
    try {
        const response = await API.get('/api/dashboard/stats');
        
        if (response.error) {
            showError('Failed to load dashboard: ' + response.error);
            return;
        }
        
        const stats = response;
        
        document.getElementById('income-value').textContent = formatCurrency(stats.income);
        document.getElementById('expenses-value').textContent = formatCurrency(stats.expenses);
        document.getElementById('balance-value').textContent = formatCurrency(stats.balance);
        
        // Render recent transactions
        const recentContainer = document.getElementById('recent-transactions');
        if (recentContainer) {
            recentContainer.innerHTML = stats.recent_transactions
                .map(t => `
                    <div class="transaction-item">
                        <div class="transaction-info">
                            <span class="transaction-type ${t.type}">${t.type.toUpperCase()}</span>
                            <div>${t.description}</div>
                            <small>${formatDate(t.date)}</small>
                        </div>
                        <div class="transaction-amount">${formatCurrency(t.amount)}</div>
                    </div>
                `)
                .join('');
        }
    } catch (e) {
        showError('Failed to load dashboard: ' + e.message);
    }
}

// Load Groups and populate dropdowns
async function loadGroupsForFormDropdowns(formType = 'both') {
    try {
        const response = await API.get('/api/groups');
        const groups = Array.isArray(response) ? response : (response?.groups || []);
        
        // Populate expense group dropdown if it exists
        if (formType === 'both' || formType === 'expense') {
            const expenseGroupSelect = document.getElementById('expense-group');
            if (expenseGroupSelect && groups.length > 0) {
                // Keep the default option
                const defaultOption = expenseGroupSelect.querySelector('option[value=""]');
                expenseGroupSelect.innerHTML = '';
                expenseGroupSelect.appendChild(defaultOption);
                
                // Add groups as options
                groups.forEach(group => {
                    const option = document.createElement('option');
                    option.value = group.group_id;
                    option.textContent = group.group_name;
                    expenseGroupSelect.appendChild(option);
                });
            }
        }
        
        // Populate income group dropdown if it exists
        if (formType === 'both' || formType === 'income') {
            const incomeGroupSelect = document.getElementById('income-group');
            if (incomeGroupSelect && groups.length > 0) {
                // Keep the default option
                const defaultOption = incomeGroupSelect.querySelector('option[value=""]');
                incomeGroupSelect.innerHTML = '';
                incomeGroupSelect.appendChild(defaultOption);
                
                // Add groups as options
                groups.forEach(group => {
                    const option = document.createElement('option');
                    option.value = group.group_id;
                    option.textContent = group.group_name;
                    incomeGroupSelect.appendChild(option);
                });
            }
        }
    } catch (e) {
        console.error('Failed to load groups:', e);
    }
}

// Handle category change for goal contribution
async function handleCategoryChange() {
    const category = document.getElementById('expense-category').value;
    const goalDropdown = document.getElementById('goal-dropdown-container');
    
    if (category === '___GOAL_CONTRIBUTION___') {
        goalDropdown.style.display = 'block';
        await loadGoalsForDropdown();
    } else {
        goalDropdown.style.display = 'none';
    }
}

// Load all active goals for dropdown
async function loadGoalsForDropdown() {
    try {
        const response = await API.get('/api/goals/all');
        const goals = Array.isArray(response) ? response : (response?.goals || []);
        const goalSelect = document.getElementById('expense-goal');
        
        if (!goalSelect) return;
        
        // Always clear existing options first
        goalSelect.innerHTML = '';
        
        if (goals.length === 0) {
            goalSelect.innerHTML = '<option value="">No active goals found</option>';
            console.log('No goals available for user');
            return;
        }
        
        // Add default option
        const defaultOption = document.createElement('option');
        defaultOption.value = '';
        defaultOption.textContent = 'Select a goal to contribute to';
        goalSelect.appendChild(defaultOption);
        
        // Add each goal as an option
        goals.forEach(goal => {
            const option = document.createElement('option');
            option.value = goal.goal_id;
            option.textContent = goal.goal_name + ' (' + goal.progress_percent + '% complete - ₹' + (goal.current_amount || 0).toFixed(2) + '/₹' + (goal.target_amount || 0).toFixed(2) + ')';
            goalSelect.appendChild(option);
        });
        
        console.log('✓ Goals loaded successfully: ' + goals.length + ' goals');
    } catch (e) {
        console.error('Error loading goals:', e.message);
        // Silently fail - don't show error to user, just show "No goals" option
        const goalSelect = document.getElementById('expense-goal');
        if (goalSelect) {
            goalSelect.innerHTML = '<option value="">No goals available</option>';
        }
    }
}

// Expenses
async function loadExpenses() {
    try {
        const response = await API.get('/api/expenses');
        
        if (response.error) {
            showError('Failed to load expenses: ' + response.error);
            return;
        }
        
        if (!Array.isArray(response)) {
            showError('Invalid response from server');
            return;
        }
        
        const container = document.getElementById('expenses-list');
        if (!container) return;
        
        if (response.length === 0) {
            container.innerHTML = '<p class="text-center text-muted">No expenses recorded yet</p>';
            return;
        }
        
        container.innerHTML = '<table><thead><tr><th>Amount</th><th>Category</th><th>Date</th><th>Group</th><th>Note</th><th></th></tr></thead><tbody>' +
            response.map(e => `
                <tr>
                    <td>${formatCurrency(e.amount)}</td>
                    <td>${e.category}</td>
                    <td>${formatDate(e.date)}</td>
                    <td><span style="font-size: 0.9em; padding: 4px 8px; background: var(--panel); border-radius: 4px;">${e.group_name || 'Personal'}</span></td>
                    <td>${e.note || '-'}</td>
                    <td style="white-space: nowrap; gap: 4px;">
                        <button class="btn btn-primary btn-sm" onclick="editExpense(${e.id}, '${e.amount}', '${e.category}', '${e.date}', '${e.note || ''}')">Edit</button>
                        <button class="btn btn-danger btn-sm" onclick="deleteExpense(${e.id})">Delete</button>
                    </td>
                </tr>
            `).join('') +
            '</tbody></table>';
    } catch (e) {
        showError('Failed to load expenses: ' + e.message);
    }
}

async function addExpense(e) {
    e.preventDefault();
    
    const category = document.getElementById('expense-category').value;
    
    // Check if this is a goal contribution
    if (category === '___GOAL_CONTRIBUTION___') {
        const goalId = document.getElementById('expense-goal').value;
        const amount = parseFloat(document.getElementById('expense-amount').value);
        const date = document.getElementById('expense-date').value;
        const note = document.getElementById('expense-note').value;
        
        if (!goalId) {
            showError('Please select a goal to contribute to');
            return;
        }
        
        try {
            const result = await API.post(`/api/goals/${goalId}/contribute`, {
                amount: amount,
                date: date,
                note: note || 'Goal contribution'
            });
            
            showSuccess('Contribution successful! ' + result.message);
            e.target.reset();
            document.getElementById('expense-date').valueAsDate = new Date();
            document.getElementById('goal-dropdown-container').style.display = 'none';
            loadExpenses();
            // Reload page to update goal progress in other sections
            setTimeout(() => window.location.reload(), 500);
        } catch (err) {
            showError('Error contributing to goal: ' + err.message);
        }
        return;
    }
    
    const groupValue = document.getElementById('expense-group').value;
    const data = {
        amount: parseFloat(document.getElementById('expense-amount').value),
        category: document.getElementById('expense-category').value,
        date: document.getElementById('expense-date').value,
        note: document.getElementById('expense-note').value
    };
    
    // Only add group_id if a group is selected
    if (groupValue) {
        data.group_id = parseInt(groupValue);
    }
    
    try {
        const result = await API.post('/api/expenses', data);
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess('Expense added successfully');
            e.target.reset();
            document.getElementById('expense-date').valueAsDate = new Date();
            loadExpenses();
        }
    } catch (e) {
        showError('Failed to add expense: ' + e.message);
    }
}

function editExpense(id, amount, category, date, note) {
    // Populate form with expense data
    document.getElementById('expense-amount').value = amount;
    document.getElementById('expense-category').value = category;
    document.getElementById('expense-date').value = date;
    document.getElementById('expense-note').value = note;
    
    // Store the expense ID for update
    window.editingExpenseId = id;
    
    // Change button text to indicate editing
    const form = document.querySelector('form[onsubmit="addExpense(event)"]');
    const button = form.querySelector('button[type="submit"]');
    const originalText = button.textContent;
    button.textContent = '💾 Update Expense';
    
    // Replace the form submission to update instead of add
    const originalHandler = form.onsubmit;
    form.onsubmit = async (e) => {
        e.preventDefault();
        
        const groupValue = document.getElementById('expense-group').value;
        const data = {
            amount: parseFloat(document.getElementById('expense-amount').value),
            category: document.getElementById('expense-category').value,
            date: document.getElementById('expense-date').value,
            note: document.getElementById('expense-note').value
        };
        
        if (groupValue) {
            data.group_id = parseInt(groupValue);
        }
        
        try {
            const result = await API.put(`/api/expenses/${window.editingExpenseId}`, data);
            
            if (result.error) {
                showError(result.error);
            } else {
                showSuccess('Expense updated successfully');
                e.target.reset();
                window.editingExpenseId = null;
                button.textContent = originalText;
                form.onsubmit = originalHandler;
                loadExpenses();
            }
        } catch (err) {
            showError('Failed to update expense: ' + err.message);
        }
    };
    
    // Scroll to form
    form.scrollIntoView({ behavior: 'smooth' });
}

async function deleteExpense(id) {
    if (!confirm('Delete this expense?')) return;
    
    try {
        const result = await API.delete(`/api/expenses/${id}`);
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess('Expense deleted');
            loadExpenses();
        }
    } catch (e) {
        showError('Failed to delete expense: ' + e.message);
    }
}

// Income
async function loadIncome() {
    try {
        const response = await API.get('/api/income');
        
        if (response.error) {
            showError('Failed to load income: ' + response.error);
            return;
        }
        
        if (!Array.isArray(response)) {
            showError('Invalid response from server');
            return;
        }
        
        const container = document.getElementById('income-list');
        if (!container) return;
        
        if (response.length === 0) {
            container.innerHTML = '<p class="text-center text-muted">No income records yet</p>';
            return;
        }
        
        container.innerHTML = '<table><thead><tr><th>Amount</th><th>Source</th><th>Date</th><th>Group</th><th></th></tr></thead><tbody>' +
            response.map(i => `
                <tr>
                    <td>${formatCurrency(i.amount)}</td>
                    <td>${i.source}</td>
                    <td>${formatDate(i.date)}</td>
                    <td><span style="font-size: 0.9em; padding: 4px 8px; background: var(--panel); border-radius: 4px;">${i.group_name || 'Personal'}</span></td>
                    <td style="white-space: nowrap; gap: 4px;">
                        <button class="btn btn-primary btn-sm" onclick="editIncome(${i.id}, '${i.amount}', '${i.source}', '${i.date}')">Edit</button>
                        <button class="btn btn-danger btn-sm" onclick="deleteIncome(${i.id})">Delete</button>
                    </td>
                </tr>
            `).join('') +
            '</tbody></table>';
    } catch (e) {
        showError('Failed to load income: ' + e.message);
    }
}

async function addIncome(e) {
    e.preventDefault();
    
    const groupValue = document.getElementById('income-group').value;
    const data = {
        amount: parseFloat(document.getElementById('income-amount').value),
        source: document.getElementById('income-source').value,
        date: document.getElementById('income-date').value
    };
    
    // Only add group_id if a group is selected
    if (groupValue) {
        data.group_id = parseInt(groupValue);
    }
    
    try {
        const result = await API.post('/api/income', data);
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess('Income added successfully');
            e.target.reset();
            loadIncome();
        }
    } catch (e) {
        showError('Failed to add income: ' + e.message);
    }
}

function editIncome(id, amount, source, date) {
    // Populate form with income data
    document.getElementById('income-amount').value = amount;
    document.getElementById('income-source').value = source;
    document.getElementById('income-date').value = date;
    
    // Store the income ID for update
    window.editingIncomeId = id;
    
    // Change button text to indicate editing
    const form = document.querySelector('form[onsubmit="addIncome(event)"]');
    const button = form.querySelector('button[type="submit"]');
    const originalText = button.textContent;
    button.textContent = '💾 Update Income';
    
    // Replace the form submission to update instead of add
    const originalHandler = form.onsubmit;
    form.onsubmit = async (e) => {
        e.preventDefault();
        
        const groupValue = document.getElementById('income-group').value;
        const data = {
            amount: parseFloat(document.getElementById('income-amount').value),
            source: document.getElementById('income-source').value,
            date: document.getElementById('income-date').value
        };
        
        if (groupValue) {
            data.group_id = parseInt(groupValue);
        }
        
        try {
            const result = await API.put(`/api/income/${window.editingIncomeId}`, data);
            
            if (result.error) {
                showError(result.error);
            } else {
                showSuccess('Income updated successfully');
                e.target.reset();
                window.editingIncomeId = null;
                button.textContent = originalText;
                form.onsubmit = originalHandler;
                loadIncome();
            }
        } catch (err) {
            showError('Failed to update income: ' + err.message);
        }
    };
    
    // Scroll to form
    form.scrollIntoView({ behavior: 'smooth' });
}

async function deleteIncome(id) {
    if (!confirm('Delete this income entry?')) return;
    
    try {
        const result = await API.delete(`/api/income/${id}`);
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess('Income deleted');
            loadIncome();
        }
    } catch (e) {
        showError('Failed to delete income: ' + e.message);
    }
}

// Analytics
async function loadAnalytics() {
    try {
        const monthlyResp = await API.get('/api/analytics/monthly');
        const categoryResp = await API.get('/api/analytics/category');
        const comparisonResp = await API.get('/api/analytics/comparison');
        const categoryGrowthResp = await API.get('/api/analytics/category-growth');
        
        // Validate responses
        if (monthlyResp.error || !monthlyResp.months) {
            console.warn('Monthly data error:', monthlyResp.error);
            renderMonthlyChart({ months: [], totals: [] });
        } else {
            renderMonthlyChart(monthlyResp);
        }
        
        if (categoryResp.error || !categoryResp.categories) {
            console.warn('Category data error:', categoryResp.error);
            renderCategoryChart({ categories: [], totals: [] });
        } else {
            renderCategoryChart(categoryResp);
        }
        
        // Render comparison
        if (!comparisonResp.error && comparisonResp.current_month !== undefined) {
            const comparisonContainer = document.getElementById('comparison-stats');
            if (comparisonContainer) {
                comparisonContainer.innerHTML = `
                    <div class="stat-card">
                        <div class="stat-label">Current Month</div>
                        <div class="stat-value">${formatCurrency(comparisonResp.current_month)}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">Previous Month</div>
                        <div class="stat-value">${formatCurrency(comparisonResp.previous_month)}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">Change</div>
                        <div class="stat-value ${comparisonResp.trend === 'up' ? 'indicator-down' : 'indicator-up'}">
                            ${comparisonResp.change_percent > 0 ? '+' : ''}${comparisonResp.change_percent}%
                        </div>
                    </div>
                `;
            }
        }
        
        // Render category growth
        if (!categoryGrowthResp.error && categoryGrowthResp.categories) {
            renderCategoryGrowth(categoryGrowthResp);
        } else {
            renderCategoryGrowth({ categories: [] });
        }
    } catch (e) {
        console.error('Analytics error:', e);
        showError('Failed to load analytics: ' + e.message);
        // Show empty charts on error
        renderMonthlyChart({ months: [], totals: [] });
        renderCategoryChart({ categories: [], totals: [] });
        renderCategoryGrowth({ categories: [] });
    }
}

function renderMonthlyChart(data) {
    const container = document.getElementById('monthly-chart');
    if (!container) return;
    
    // Handle empty data
    if (!data.months || data.months.length === 0) {
        container.innerHTML = `
            <div style="text-align: center; padding: 40px; color: var(--subtle);">
                <p>No expense data yet. Start adding expenses to see your monthly trends!</p>
            </div>
        `;
        return;
    }
    
    // Simple bar chart using HTML/CSS
    const max = Math.max(...data.totals, 1); // Prevent division by zero
    container.innerHTML = `
        <div style="display: flex; align-items: flex-end; gap: 4px; height: 200px; justify-content: center;">
            ${data.months.map((month, i) => `
                <div style="flex: 1; max-width: 60px; display: flex; flex-direction: column; align-items: center;">
                    <div style="display: flex; flex-direction: column; align-items: center; width: 100%;">
                        <small style="font-size: 11px; color: var(--text); margin-bottom: 4px;">${data.totals[i] > 0 ? formatCurrency(data.totals[i]) : '0'}</small>
                        <div style="background: linear-gradient(to top, var(--accent), var(--accent-hover)); width: 100%; height: ${(data.totals[i] / max) * 150}px; border-radius: 4px 4px 0 0; min-height: 8px;"></div>
                    </div>
                    <small style="margin-top: 8px; text-align: center; font-size: 11px; color: var(--subtle);">${month}</small>
                </div>
            `).join('')}
        </div>
    `;
}

function renderCategoryChart(data) {
    const container = document.getElementById('category-chart');
    if (!container) return;
    
    // Handle empty data
    if (!data.categories || data.categories.length === 0) {
        container.innerHTML = `
            <div style="text-align: center; padding: 40px; color: var(--subtle);">
                <p>No category data yet. Add expenses to track spending by category!</p>
            </div>
        `;
        return;
    }
    
    const total = data.totals.reduce((a, b) => a + b, 0);
    if (total === 0) {
        container.innerHTML = `
            <div style="text-align: center; padding: 40px; color: var(--subtle);">
                <p>No expenses recorded yet.</p>
            </div>
        `;
        return;
    }
    
    container.innerHTML = `
        ${data.categories.map((cat, idx) => `
            <div style="margin-bottom: 16px; animation: itemSlide 0.3s ease-out ${idx * 50}ms backwards;">
                <div style="display: flex; justify-content: space-between; margin-bottom: 6px;">
                    <span style="font-weight: 500;">${cat}</span>
                    <span style="color: var(--accent); font-weight: 600;">${formatCurrency(data.totals[idx])}</span>
                </div>
                <div style="background: var(--panel); height: 8px; border-radius: 4px; overflow: hidden;">
                    <div style="background: linear-gradient(to right, var(--accent), var(--accent-hover)); height: 100%; width: ${(data.totals[idx] / total) * 100}%; border-radius: 4px;"></div>
                </div>
            </div>
        `).join('')}
    `;
}

function renderCategoryGrowth(data) {
    const container = document.getElementById('category-growth');
    if (!container) return;
    
    // Handle empty data
    if (!data.categories || data.categories.length === 0) {
        container.innerHTML = `
            <div style="text-align: center; padding: 40px; color: var(--subtle);">
                <p>No category growth data yet. Add expenses in multiple months to see growth trends!</p>
            </div>
        `;
        return;
    }
    
    container.innerHTML = `
        ${data.categories.map((item, idx) => {
            const growthClass = item.growth_percent > 0 ? 'indicator-down' : (item.growth_percent < 0 ? 'indicator-up' : '');
            const growthSign = item.growth_percent > 0 ? '+' : '';
            return `
                <div style="margin-bottom: 16px; animation: itemSlide 0.3s ease-out ${idx * 50}ms backwards;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                        <span style="font-weight: 500;">${item.category}</span>
                        <div style="display: flex; gap: 12px; align-items: center;">
                            <div style="text-align: right;">
                                <div style="font-size: 12px; color: var(--subtle);">This month</div>
                                <div style="color: var(--accent); font-weight: 600; font-size: 14px;">${formatCurrency(item.current)}</div>
                            </div>
                            <div style="text-align: right;">
                                <div style="font-size: 12px; color: var(--subtle);">Growth</div>
                                <div style="font-weight: 600; font-size: 14px;" class="${growthClass}">${growthSign}${item.growth_percent}%</div>
                            </div>
                        </div>
                    </div>
                    <div style="background: var(--panel); height: 2px; border-radius: 1px;"></div>
                </div>
            `;
        }).join('')}
    `;
}

// Notifications
async function loadNotifications() {
    try {
        const memoryResp = await API.get('/api/notifications/memory');
        const nudgesResp = await API.get('/api/notifications/nudges');
        const missingResp = await API.get('/api/notifications/missing');
        
        const memory = memoryResp.error ? { notifications: [] } : memoryResp;
        const nudges = nudgesResp.error ? { nudges: [] } : nudgesResp;
        const missing = missingResp.error ? { missing: [] } : missingResp;
        
        const container = document.getElementById('notifications-list');
        if (!container) return;
        
        const all = [
            ...memory.notifications,
            ...nudges.nudges,
            ...missing.missing
        ];
        
        if (all.length === 0) {
            container.innerHTML = '<p class="text-center text-muted">No notifications at this time</p>';
            return;
        }
        
        container.innerHTML = all
            .map(n => `
                <div class="notification ${n.priority || n.type}">
                    <div class="notification-icon">${n.icon || '📌'}</div>
                    <div class="notification-content">
                        <div class="notification-title">${n.title || n.message}</div>
                        <div class="notification-message">${n.message || n.title}</div>
                    </div>
                </div>
            `)
            .join('');
    } catch (e) {
        showError('Failed to load notifications: ' + e.message);
    }
}

// Groups
async function createGroup(e) {
    e.preventDefault();
    
    const groupName = document.getElementById('group-name').value;
    
    try {
        const result = await API.post('/api/group/create', { group_name: groupName });
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess(`Group created! Share code: ${result.group_code}`);
            document.getElementById('group-name').value = '';
            loadGroups();
        }
    } catch (e) {
        showError('Failed to create group: ' + e.message);
    }
}

async function joinGroup(e) {
    e.preventDefault();
    
    const code = document.getElementById('group-code').value;
    
    try {
        const result = await API.post('/api/group/join', { code });
        
        if (result.error) {
            showError(result.error);
        } else {
            showSuccess(result.message);
            document.getElementById('group-code').value = '';
            loadGroups();
        }
    } catch (e) {
        showError('Failed to join group: ' + e.message);
    }
}

async function loadGroups() {
    // Implementation depends on API endpoint
}
