// The NIT Srinagar header and footer around one centred white panel.
export default function PageFrame({ children }) {
  return (
    <>
      <header>
        <div className="site-topbar">
          <div className="site-topbar-inner">
            <strong>Mess Inventory</strong>
          </div>
        </div>
        {/* Text only until the college approves a logo. */}
        <div className="site-brand">
          <div className="site-brand-inner">
            <div className="brand-name">
              <span className="brand-full brand-hindi" lang="hi">
                राष्ट्रीय प्रौद्योगिकी संस्थान श्रीनगर
              </span>
              <span className="brand-full brand-english">
                National Institute of Technology Srinagar · Mess Inventory
              </span>
              <span className="brand-short">NIT Srinagar · Mess Inventory</span>
            </div>
          </div>
        </div>
      </header>
      <main>
        <div className="panel narrow-panel">{children}</div>
      </main>
      {/* Remove the second line only when the college approves a launch. */}
      <footer className="site-footer">
        <div className="site-footer-inner">
          <div>NIT Srinagar Mess Inventory</div>
          <div>Demo for review, not an official NIT Srinagar service</div>
        </div>
      </footer>
    </>
  );
}
