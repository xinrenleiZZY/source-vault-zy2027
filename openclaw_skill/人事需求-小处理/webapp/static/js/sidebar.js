const sidebarItems = [
    { page: 'hardware', icon: 'bi-pc-display', text: '硬件信息管理' },
];

const sidebarNav = document.getElementById('navList');
const pageTitle = document.getElementById('pageTitle');

function renderSidebar() {
    const currentPage = 'hardware';
    sidebarNav.innerHTML = sidebarItems.map(item => {
        const active = item.page === currentPage ? 'active' : '';
        return `
            <li class="nav-item">
                <a class="nav-link ${active}" href="#" data-page="${item.page}">
                    <i class="bi ${item.icon}"></i>
                    <span>${item.text}</span>
                </a>
            </li>
        `;
    }).join('');

    sidebarNav.querySelectorAll('.nav-link').forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            const page = link.dataset.page;
            switchPage(page);
        });
    });
}

function switchPage(page) {
    const item = sidebarItems.find(i => i.page === page);
    if (item) {
        pageTitle.textContent = item.text;
    }

    document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
    document.querySelector(`.nav-link[data-page="${page}"]`)?.classList.add('active');

    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    const targetPage = document.getElementById(`page-${page}`);
    if (targetPage) {
        targetPage.classList.add('active');
    }

    document.querySelectorAll('.sidebar.open')?.forEach(s => s.classList.remove('open'));
    document.getElementById('sidebarOverlay')?.classList.remove('show');
}

let isCollapsed = localStorage.getItem('sidebar_collapsed') === 'true';

function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    const mainContent = document.getElementById('mainContent');
    const collapseIcon = document.getElementById('collapseIcon');
    const collapseText = document.getElementById('collapseText');

    if (window.innerWidth <= 768) return;

    isCollapsed = !isCollapsed;
    sidebar.classList.toggle('collapsed', isCollapsed);

    if (isCollapsed) {
        collapseIcon.className = 'bi bi-chevron-right';
        collapseText.textContent = '展开';
        document.querySelectorAll('.nav-link span').forEach(s => s.style.display = 'none');
        const footer = document.querySelector('.sidebar-footer');
        if (footer) footer.style.display = 'none';
    } else {
        collapseIcon.className = 'bi bi-chevron-left';
        collapseText.textContent = '收起菜单';
        document.querySelectorAll('.nav-link span').forEach(s => s.style.display = '');
        const footer = document.querySelector('.sidebar-footer');
        if (footer) footer.style.display = '';
    }
    localStorage.setItem('sidebar_collapsed', String(isCollapsed));
}

function toggleMobileMenu() {
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebarOverlay');
    sidebar.classList.toggle('open');
    overlay.classList.toggle('show');
}

function closeMobileMenu() {
    document.getElementById('sidebar')?.classList.remove('open');
    document.getElementById('sidebarOverlay')?.classList.remove('show');
}

function loadSidebarState() {
    if (window.innerWidth <= 768) return;
    if (isCollapsed) {
        setTimeout(toggleSidebar, 50);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    renderSidebar();
    loadSidebarState();
});
