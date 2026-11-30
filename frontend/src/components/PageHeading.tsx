import React from "react";

interface PageHeadingProps {
  title: string;
  subtitle: string;
  /** Small pill shown top-right, e.g. "SAMPLE UI", "SYNTHETIC HISTORY" */
  chip?: string;
}

export const PageHeading: React.FC<PageHeadingProps> = ({ title, subtitle, chip }) => (
  <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
    <div className="min-w-0">
      <div className="hs-breadcrumb">Workspace &nbsp;/&nbsp; Healthspan</div>
      <h1 className="hs-title mt-2">{title}</h1>
      <p className="hs-subtitle mt-1.5">{subtitle}</p>
    </div>
    {chip && <span className="hs-chip hs-chip-info shrink-0 sm:mt-3">{chip}</span>}
  </div>
);

export default PageHeading;
