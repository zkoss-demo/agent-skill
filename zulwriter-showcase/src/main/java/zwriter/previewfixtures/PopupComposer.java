package zwriter.previewfixtures;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;
import org.zkoss.zk.ui.select.annotation.Wire;
import org.zkoss.zk.ui.util.Clients;
import org.zkoss.zul.Button;

/**
 * Composer for {@code preview-fixtures/popup-covers.zul} and {@code popup-beside.zul}: pressing
 * Save shows a notification anchored to it. The pages differ only in the {@code popupPosition}
 * custom attribute of #save, so one covers the Reset button next to Save and the other does not.
 */
public class PopupComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;
    private static final int NOTIFICATION_MILLIS = 8000;

    @Wire
    private Button save;

    @Listen("onClick = #save")
    public void saved() {
        String position = (String) save.getAttribute("popupPosition");
        Clients.showNotification("Your changes have been saved.", "info", save, position,
                NOTIFICATION_MILLIS);
    }
}
